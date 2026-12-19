"""FFmpeg control: build the filter chain, render previews, process videos, transcribe."""

import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from .i18n import tr
from .settings import ChainSettings, TranscribeSettings

MODELS_DIR = Path(__file__).resolve().parent / "models"
RNN_MODELS = {"std": "Spraak · Xiph RNNoise (standaard)", "cb": "Opnameruis · GregorR conjoined-burgers"}

# Containers that accept almost any video codec unchanged (stream copy)
COPY_SAFE_SUFFIXES = {".mp4", ".m4v", ".mov", ".mkv"}

PROGRESS_KEYS = {
    "frame", "fps", "bitrate", "total_size", "out_time_us", "out_time_ms", "out_time",
    "dup_frames", "drop_frames", "speed", "progress",
}


# A windowed app on Windows would otherwise flash a console window for every ffmpeg call
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def use_bundled_ffmpeg():
    """Puts the FFmpeg that ships with the installers (if any) in front of PATH."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    folder = base / "ffmpeg"
    if (folder / exe).is_file() and str(folder) not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
        return str(folder)
    return None


use_bundled_ffmpeg()


class Cancelled(Exception):
    pass


def ffmpeg_available():
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


@functools.lru_cache(maxsize=1)
def has_soxr():
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-buildconf"], capture_output=True, text=True,
                             **NO_WINDOW).stdout
        return "libsoxr" in out
    except OSError:
        return False


def rnn_models_available():
    return {k: v for k, v in RNN_MODELS.items() if (MODELS_DIR / f"{k}.rnnn").is_file()}


def default_output_path(input_path):
    p = Path(input_path)
    suffix = p.suffix.lower() if p.suffix.lower() in COPY_SAFE_SUFFIXES else ".mkv"
    return str(p.with_name(f"{p.stem}_verbeterd{suffix}"))


def _rate(text):
    try:
        a, _, b = str(text).partition("/")
        return float(a) / float(b or 1) if float(b or 1) else 0.0
    except ValueError:
        return 0.0


def probe(path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, **NO_WINDOW,
    )
    if res.returncode != 0:
        raise RuntimeError(tr("ffprobe kan dit bestand niet lezen:") + "\n" + res.stderr.strip())
    data = json.loads(res.stdout or "{}")
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)

    def num(value, cast=float, default=0):
        try:
            return cast(value)
        except (TypeError, ValueError):
            return default

    info = {
        "path": str(path),
        "duration": num(fmt.get("duration")),
        "has_audio": audio is not None,
        "has_video": video is not None,
        "audio_codec": audio.get("codec_name", "?") if audio else None,
        "sample_rate": num(audio.get("sample_rate"), int) if audio else 0,
        "channels": num(audio.get("channels"), int) if audio else 0,
        "audio_bitrate": num(audio.get("bit_rate"), int) if audio else 0,
        "video_codec": video.get("codec_name") if video else None,
        "width": num(video.get("width"), int) if video else 0,
        "fps": _rate(video.get("avg_frame_rate") or video.get("r_frame_rate")) if video else 0,
        "height": num(video.get("height"), int) if video else 0,
    }
    if audio and not info["duration"]:
        info["duration"] = num(audio.get("duration"))
    return info


def decode_audio(path, sample_rate, start=0.0, duration=None, mono=True):
    """Decodes audio into a float32 numpy array."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", str(path), "-map", "0:a:0", "-vn"]
    if mono:
        cmd += ["-ac", "1"]
    cmd += ["-ar", str(sample_rate), "-f", "f32le", "-"]
    res = subprocess.run(cmd, capture_output=True, **NO_WINDOW)
    if res.returncode != 0:
        raise RuntimeError(tr("Audio decoderen mislukt:") + "\n" + res.stderr.decode(errors="replace").strip())
    return np.frombuffer(res.stdout, dtype=np.float32).copy()


# ---------------------------------------------------------------- filter chain

def _db_to_lin(db):
    return 10 ** (db / 20.0)


def _g(x):
    """Compact number formatting for filter parameters."""
    return f"{x:.6g}"


def chain_parts(s: ChainSettings):
    """The filter chain in three parts: (format, before noise reduction, noise reduction, after).

    Split so the noise monitor can tap the signal around the denoiser, and the noise print can be
    learned from a sample that runs through exactly the same filters first.
    """
    fmt = [f"aresample={s.sample_rate}" + (":resampler=soxr:precision=28" if has_soxr() else ""),
           "aformat=sample_fmts=flt" + (":channel_layouts=mono" if s.mono else "")]
    pre, dn, post = [], [], []

    # 1. Repair (before gain, so clipping detection sees the original levels)
    if s.declip:
        pre.append("adeclip")
    if abs(s.pre_gain_db) >= 0.05:
        pre.append(f"volume={_g(s.pre_gain_db)}dB")
    if s.declick:
        pre.append("adeclick")

    # 2. Low cut and hum
    if s.highpass_enabled:
        hp = f"highpass=f={_g(s.highpass_hz)}:p=2:t=q:w=0.707"
        pre.append(hp)
        if s.highpass_steep:
            pre.append(hp)
    if s.hum_enabled:
        nyquist = s.sample_rate / 2
        for h in range(1, int(s.hum_harmonics) + 1):
            fh = s.hum_freq * h
            if fh < nyquist * 0.9:
                pre.append(f"bandreject=f={_g(fh)}:t=q:w=15")

    # 3. Noise reduction
    mode = effective_denoise_mode(s)
    if mode in ("rnn", "rnn+fft"):
        dn.append(f"arnndn=m={s.rnn_model}.rnnn:mix={_g(min(max(s.rnn_mix, 0.0), 1.0))}")
    if mode in ("fft", "rnn+fft"):
        nr = min(max(s.fft_reduction_db, 0.5), 60.0)
        nf = min(max(s.noise_floor_db, -80.0), -20.0)
        gs = int(min(max(s.fft_smoothing, 0), 50))
        dn.append(f"afftdn=nr={_g(nr)}:nf={_g(nf)}:tn={1 if s.track_noise else 0}:gs={gs}")

    if s.gate_enabled:
        thr = min(max(_db_to_lin(s.gate_threshold_db), 1e-6), 1.0)
        rng = min(max(_db_to_lin(-abs(s.gate_range_db)), 1e-6), 1.0)
        post.append(f"agate=threshold={_g(thr)}:range={_g(rng)}:ratio=3:attack=8:release=250:knee=2:detection=rms")

    # 4. Equalizer
    if s.eq_enabled:
        nyquist = s.sample_rate / 2
        for b in s.eq_bands:
            if not b.enabled or abs(b.gain) < 0.05 or b.freq >= nyquist * 0.95:
                continue
            name = {"peak": "equalizer", "lowshelf": "lowshelf", "highshelf": "highshelf"}[b.kind]
            post.append(f"{name}=f={_g(b.freq)}:t=q:w={_g(b.q)}:g={_g(b.gain)}")

    # 5. Dynamics
    if s.limiter_enabled:
        lim = min(max(_db_to_lin(s.limiter_ceiling_db), 0.0625), 1.0)
        post.append(f"alimiter=limit={_g(lim)}:attack=1:release=60:level=0")
    if s.comp_enabled:
        knee = min(max(_db_to_lin(s.comp_knee_db), 1.0), 8.0)
        post.append(
            f"acompressor=threshold={_g(s.comp_threshold_db)}dB:ratio={_g(min(max(s.comp_ratio, 1), 20))}"
            f":attack={_g(s.comp_attack_ms)}:release={_g(s.comp_release_ms)}:knee={_g(knee)}"
        )
    strength = min(max(s.leveler_strength, 0.0), 100.0) / 100.0
    lev_thr = min(max(_db_to_lin(s.leveler_threshold_db), 0.0), 0.99)
    if s.leveler_mode == "dynaudnorm":
        gauss = int(round(31 - strength * 24)) | 1
        maxgain = 3 + strength * 27
        post.append(f"dynaudnorm=f=200:g={gauss}:m={_g(maxgain)}:p=0.9:t={_g(lev_thr)}:b=1")
    elif s.leveler_mode == "speechnorm":
        exp = 1.5 + strength * 23.5
        post.append(f"speechnorm=e={_g(exp)}:c=2:r=0.0002:f=0.001:p=0.9:t={_g(lev_thr)}:l=1")

    # 6. Colour
    if s.deesser_enabled:
        post.append(f"deesser=i={_g(min(max(s.deesser_intensity, 0), 1))}:m=0.5:f=0.5")
    if s.exciter_enabled:
        freq = min(max(s.exciter_freq, 2000), 12000)
        post.append(f"aexciter=amount={_g(s.exciter_amount)}:drive=6:blend=0:freq={_g(freq)}:ceil=16000")
    if s.lowpass_enabled and s.lowpass_hz < s.sample_rate / 2 * 0.95:
        post.append(f"lowpass=f={_g(s.lowpass_hz)}:p=2")

    # 7. Mastering: tone tilt around ~1 kHz, gentle 3-band compression, warmth (soft saturation)
    if s.master_enabled:
        tilt = min(max(s.master_tilt_db, -6.0), 6.0)
        if abs(tilt) >= 0.1:
            post.append(f"lowshelf=f=300:t=q:w=0.6:g={_g(-tilt / 2)}")
            post.append(f"highshelf=f=3000:t=q:w=0.6:g={_g(tilt / 2)}")
        amount = min(max(s.master_multiband, 0.0), 100.0) / 100.0
        if amount > 0.01:
            thr = -24 - 8 * amount
            out = thr + (0 - thr) / (1 + 3 * amount)
            curve = f"-90/-90,{_g(thr)}/{_g(thr)},0/{_g(out)}"
            post.append(f"mcompand=args='0.008,0.15 6 {curve} 250 | 0.004,0.08 6 {curve} 4000 "
                        f"| 0.002,0.05 6 {curve} 22000'")
        warmth = min(max(s.master_warmth, 0.0), 100.0) / 100.0
        if warmth > 0.01:
            drive = 1 + 8 * warmth
            post += [f"volume={_g(drive)}dB", "asoftclip=type=tanh:oversample=4", f"volume={_g(-drive)}dB"]
    return fmt, pre, dn, post


def effective_denoise_mode(s: ChainSettings):
    """The noise reduction that will really run (neural falls back to spectral without its model)."""
    mode = s.denoise_mode
    if mode in ("rnn", "rnn+fft") and s.rnn_model not in rnn_models_available():
        return "fft"
    return mode


def build_chain(s: ChainSettings):
    """Builds the FFmpeg filter chain (a list of filters) in a fixed, professional order."""
    fmt, pre, dn, post = chain_parts(s)
    return fmt + pre + dn + post


def chain_string(s: ChainSettings):
    return ",".join(build_chain(s))


def noise_print_active(s: ChainSettings):
    return (s.noise_print and s.noise_sample_len >= 0.3
            and effective_denoise_mode(s) in ("fft", "rnn+fft"))


@functools.lru_cache(maxsize=64)
def _latency(chain, sample_rate):
    """Delay (in samples) that a filter chain adds, measured by sending one click through it.

    Spectral (afftdn) and neural (arnndn) noise reduction delay the sound by 25 and 10 ms; without
    compensation the audio would lag the picture and A/B in the preview would not line up.
    """
    if not chain:
        return 0
    at = sample_rate // 2
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
           f"aevalsrc='if(eq(n\\,{at})\\,0.5\\,0)':s={sample_rate}:d=1.5",
           "-af", f"aformat=sample_fmts=flt:channel_layouts=mono,{chain}", "-ac", "1", "-f", "f32le", "-"]
    res = subprocess.run(cmd, capture_output=True, cwd=str(MODELS_DIR), **NO_WINDOW)
    x = np.frombuffer(res.stdout, dtype=np.float32)
    if res.returncode != 0 or len(x) <= at or float(np.max(np.abs(x))) < 1e-4:
        return 0
    return max(int(np.argmax(np.abs(x))) - at, 0)


def audio_graph(s: ChainSettings, sampled=False, monitor=False, extra=None):
    """filter_complex for the chain. Input [0:a:0] is the audio, [1:a:0] the noise sample when `sampled`.

    - sampled: the sample runs through the chain first while afftdn learns its noise print from it;
      it is cut off again afterwards.
    - monitor: instead of the result, outputs what the noise reduction removed (dry minus denoised).
    - The chain's own delay is compensated, so the output lines up with the input sample for sample.
    """
    fmt, pre, dn, post = chain_parts(s)
    f = ",".join(fmt)
    head, src = "", "[0:a:0]"
    skip = 0
    if sampled:
        L = s.noise_sample_len
        head = (f"[1:a:0]{f}[ns];[0:a:0]{f}[ms];[ns][ms]concat=n=2:v=0:a=1,"
                f"asendcmd=c='0.02 afftdn sn start;{L - 0.02:.3f} afftdn sn stop'")
        skip = int(round(L * s.sample_rate))
    else:
        head = f"{src}{f}"
    if monitor:
        body = ",".join(pre + ["asplit=2[dry][wet]"])
        delay = _latency(",".join(pre + dn), s.sample_rate) - _latency(",".join(pre), s.sample_rate)
        g = (f"{head},{body};[wet]{','.join(dn) or 'anull'}[den];"
             f"[dry]adelay=delays={max(delay, 0)}S:all=1[dd];[dd][den]amix=inputs=2:weights=1 -1:normalize=0")
        latency = max(delay, 0) + _latency(",".join(pre), s.sample_rate)
    else:
        rest = ",".join(pre + dn + post)
        g = f"{head}" + (f",{rest}" if rest else "")
        latency = _latency(rest, s.sample_rate)
    if skip + latency:
        g += f",atrim=start_sample={skip + latency},asetpts=PTS-STARTPTS"
    if latency:
        g += f",apad=pad_len={latency}"
    if extra:
        g += f",{extra}"
    return g + "[aout]"


def chain_inputs(input_path, s: ChainSettings, start=None, duration=None, monitor=False, extra=None):
    """ffmpeg arguments: inputs + filter_complex + map, for the chain on (part of) one file."""
    args = []
    if start is not None:
        args += ["-ss", f"{start:.3f}"]
    if duration is not None:
        args += ["-t", f"{duration:.3f}"]
    args += ["-i", str(input_path)]
    sampled = noise_print_active(s)
    if sampled:
        args += ["-ss", f"{s.noise_sample_start:.3f}", "-t", f"{s.noise_sample_len:.3f}", "-i", str(input_path)]
    return args + ["-filter_complex", audio_graph(s, sampled, monitor, extra), "-map", "[aout]", "-vn"]


# ---------------------------------------------------------------- running ffmpeg

class FFmpegRunner:
    """Runs ffmpeg with progress reporting and cancellation."""

    def __init__(self, log=None):
        self.log = log or (lambda text: None)
        self.cancelled = False
        self._proc = None

    def cancel(self):
        self.cancelled = True
        proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()

    def check(self):
        if self.cancelled:
            raise Cancelled()

    def run(self, args, duration=None, progress=None, loglevel="warning", capture=False):
        self.check()
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", loglevel,
               "-progress", "pipe:1", "-nostats"] + [str(a) for a in args]
        self._proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1, cwd=str(MODELS_DIR), **NO_WINDOW,
        )
        captured = []
        for line in self._proc.stdout:
            line = line.rstrip()
            key, _, value = line.partition("=")
            if key in PROGRESS_KEYS and " " not in key:
                if key == "out_time_us" and progress and duration:
                    try:
                        progress(min(max(int(value) / 1e6 / duration, 0.0), 1.0))
                    except ValueError:
                        pass
                continue
            if capture:
                captured.append(line)
            elif line:
                self.log(line)
        self._proc.wait()
        code = self._proc.returncode
        self._proc = None
        self.check()
        if code != 0:
            tail = "\n".join(captured[-15:])
            raise RuntimeError((tr("FFmpeg stopte met foutcode {code}.").format(code=code) + "\n" + tail).strip())
        return "\n".join(captured)

    def measure_loudness(self, wav, target):
        out = self.run([
            "-i", wav, "-af",
            f"loudnorm=I={_g(target.target_lufs)}:TP={_g(target.true_peak_db)}:LRA=11:print_format=json",
            "-f", "null", "-",
        ], loglevel="info", capture=True)
        match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", out, re.S)
        if not match:
            raise RuntimeError(tr("Loudness-meting gaf geen resultaat."))
        data = json.loads(match.group(0))
        try:
            if not np.isfinite(float(data["input_i"])) or float(data["input_i"]) < -70:
                return None   # (near) silence: do not normalise
        except (TypeError, ValueError):
            return None
        return data


def loudnorm_apply(measured, s: ChainSettings):
    if not measured:
        return f"alimiter=limit={_g(_db_to_lin(s.true_peak_db))}:level=0"
    return (
        f"loudnorm=I={_g(s.target_lufs)}:TP={_g(s.true_peak_db)}:LRA=11"
        f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
        f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
        f":offset={measured['target_offset']}:linear=true:print_format=summary"
    )


def final_audio_filter(measured, s: ChainSettings):
    if s.loudness_enabled:
        f = loudnorm_apply(measured, s)
    else:
        f = "alimiter=limit=0.97:level=0"
    return f"{f},aresample={s.sample_rate}"


# ---------------------------------------------------------------- preview

def render_preview(runner, input_path, start, duration, s: ChainSettings, workdir, match_loudness=True,
                   monitor=False):
    """Renders the original and processed excerpt as 16-bit wav files, both ready to play.

    monitor=True: the processed file holds what the noise reduction removes (made audible).
    """
    src_raw = os.path.join(workdir, "a_raw.wav")
    proc_raw = os.path.join(workdir, "b_raw.wav")
    src_out = os.path.join(workdir, "preview_original.wav")
    proc_out = os.path.join(workdir, "preview_processed.wav")
    seek = ["-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(input_path), "-map", "0:a:0", "-vn"]

    runner.run(seek + ["-af", f"aresample={s.sample_rate},aformat=channel_layouts=mono",
                       "-c:a", "pcm_f32le", src_raw])
    runner.run(chain_inputs(input_path, s, start, duration, monitor=monitor) + ["-c:a", "pcm_f32le", proc_raw])

    measured = runner.measure_loudness(proc_raw, s) if (s.loudness_enabled or monitor) else None
    final = final_audio_filter(measured, s) if not monitor else (
        f"{loudnorm_apply(measured, s)},aresample={s.sample_rate}")
    runner.run(["-i", proc_raw, "-af", final, "-c:a", "pcm_s16le", proc_out])

    if match_loudness:
        measured_src = runner.measure_loudness(src_raw, s)
        runner.run(["-i", src_raw, "-af", f"{loudnorm_apply(measured_src, s)},aresample={s.sample_rate}",
                    "-c:a", "pcm_s16le", src_out])
    else:
        runner.run(["-i", src_raw, "-af", "alimiter=limit=0.99:level=0", "-c:a", "pcm_s16le", src_out])
    return src_out, proc_out


# ---------------------------------------------------------------- cutting

def keep_segments(cuts, duration):
    """The parts that remain after removing `cuts` (list of (start, end)) from 0..duration."""
    keep, pos = [], 0.0
    for a, b in normalize_cuts(cuts, duration):
        if a - pos > 0.01:
            keep.append((pos, a))
        pos = b
    if duration - pos > 0.01:
        keep.append((pos, duration))
    return keep


def normalize_cuts(cuts, duration=None):
    """Sorted, merged, clamped cut ranges."""
    out = []
    for a, b in sorted((min(a, b), max(a, b)) for a, b in cuts or []):
        a = max(a, 0.0)
        if duration is not None:
            b = min(b, duration)
        if b - a < 0.01:
            continue
        if out and a <= out[-1][1] + 0.005:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def cut_graph(keep, kind, source, fade=0.008):
    """filter_complex lines that keep only the `keep` ranges of `source` (e.g. "0:a" or "0:v").

    kind "a": audio, output [a]; every piece gets an 8 ms fade in and out so the joins do not click.
    kind "v": video, output [v].
    """
    n = len(keep)
    split = "asplit" if kind == "a" else "split"
    lines = [f"[{source}]{split}={n}" + "".join(f"[s{kind}{i}]" for i in range(n))] if n > 1 else \
            [f"[{source}]{'anull' if kind == 'a' else 'null'}[s{kind}0]"]
    for i, (start, end) in enumerate(keep):
        if kind == "a":
            length = end - start
            fd = min(fade, length / 4)
            lines.append(f"[sa{i}]atrim=start={start:.4f}:end={end:.4f},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:d={fd:.4f},afade=t=out:st={max(length - fd, 0):.4f}:d={fd:.4f}[pa{i}]")
        else:
            lines.append(f"[sv{i}]trim=start={start:.4f}:end={end:.4f},setpts=PTS-STARTPTS[pv{i}]")
    lines.append("".join(f"[p{kind}{i}]" for i in range(n))
                 + f"concat=n={n}:v={1 if kind == 'v' else 0}:a={1 if kind == 'a' else 0}[{kind}]")
    return ";\n".join(lines)


@functools.lru_cache(maxsize=1)
def video_encoders():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True,
                         **NO_WINDOW).stdout
    return {name for name in ("libx264", "libx265") if f" {name} " in out}


def video_encode_args(s: ChainSettings):
    encoders = video_encoders()
    crf = int(min(max(s.video_quality, 14), 32))
    if s.video_codec == "hevc" and "libx265" in encoders:
        return ["-c:v", "libx265", "-crf", str(crf + 4), "-preset", "medium", "-tag:v", "hvc1", "-pix_fmt", "yuv420p"]
    if "libx264" in encoders:
        return ["-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p"]
    return ["-c:v", "mpeg4", "-q:v", "3"]


def thumbnail_strip(path, duration, out_png, count=24, height=72):
    """One PNG with `count` frames side by side, evenly spread over the video (for the timeline)."""
    rate = max(count / max(duration, 0.1), 0.001)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-an",
           "-vf", f"fps={rate:.6f},scale=-2:{height},tile={count}x1", "-frames:v", "1", str(out_png)]
    res = subprocess.run(cmd, capture_output=True, **NO_WINDOW)
    return out_png if res.returncode == 0 and Path(out_png).exists() else None


# ---------------------------------------------------------------- full processing

def process_video(runner, input_path, output_path, s: ChainSettings, ts: TranscribeSettings,
                  progress=None, stage=None, cuts=None):
    """Full pipeline. Returns (output_path, transcript_paths).

    cuts: list of (start, end) ranges to remove. Without cuts the picture is copied untouched; with
    cuts it has to be re-encoded (cuts land on exact frames, not just on keyframes).
    """
    input_path = str(Path(input_path).resolve())
    output_path = str(Path(output_path).resolve())
    if Path(input_path) == Path(output_path):
        raise RuntimeError(tr("Output mag niet hetzelfde bestand zijn als de input."))
    info = probe(input_path)
    if not info["has_audio"]:
        raise RuntimeError(tr("Dit bestand bevat geen audiospoor."))
    duration = info["duration"] or None
    cuts = normalize_cuts(cuts, duration) if cuts else []
    keep = keep_segments(cuts, duration) if cuts and duration else None
    if keep is not None and not keep:
        raise RuntimeError(tr("Er blijft niets over na het knippen."))
    out_duration = sum(b - a for a, b in keep) if keep else duration

    plan = [("Audioketen toepassen", 0.45), ("Luidheid meten", 0.1),
            ("Video samenstellen", 0.45 if not keep else 0.6)]
    if keep:
        plan.insert(1, ("Knippen", 0.1))
    if ts.enabled:
        plan = [(n, w * 0.6) for n, w in plan] + [("Transcriberen", 0.4)]
    total = sum(w for _, w in plan)
    offsets, acc = {}, 0.0
    for name, weight in plan:
        offsets[name] = (acc / total, weight / total)
        acc += weight

    def step(name):
        if stage:
            stage(name)
        base, weight = offsets[name]
        return (lambda frac: progress(base + weight * frac)) if progress else None

    workdir = tempfile.mkdtemp(prefix="viautu_")
    clean_wav = os.path.join(workdir, "clean.wav")
    try:
        runner.log(tr("Filterketen: {chain}").format(chain=chain_string(s)))
        if noise_print_active(s):
            runner.log(tr("Ruisprofiel uit {start}–{end} s").format(
                start=f"{s.noise_sample_start:.1f}", end=f"{s.noise_sample_start + s.noise_sample_len:.1f}"))
        cb = step("Audioketen toepassen")
        runner.run(chain_inputs(input_path, s) + ["-c:a", "pcm_f32le", clean_wav], duration, cb)

        if keep:
            cb = step("Knippen")
            runner.log(tr("Knippen: {n} delen blijven over, {d} s van de {t} s").format(
                n=len(keep), d=f"{out_duration:.1f}", t=f"{duration:.1f}"))
            cut_wav = os.path.join(workdir, "clean_cut.wav")
            audio_script = os.path.join(workdir, "cut_audio.txt")
            Path(audio_script).write_text(cut_graph(keep, "a", "0:a"), encoding="utf-8")
            runner.run(["-i", clean_wav, "-filter_complex_script", audio_script, "-map", "[a]",
                        "-c:a", "pcm_f32le", cut_wav], out_duration, cb)
            clean_wav = cut_wav

        cb = step("Luidheid meten")
        measured = runner.measure_loudness(clean_wav, s) if s.loudness_enabled else None
        if measured:
            runner.log(tr("Gemeten na keten: {i} LUFS, piek {tp} dBTP → doel {t} LUFS").format(
                i=f"{float(measured['input_i']):.1f}", tp=f"{float(measured['input_tp']):.1f}", t=f"{s.target_lufs:.1f}"))
        if cb:
            cb(1.0)

        cb = step("Video samenstellen")
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        channels = "1" if s.output_channels == "mono" else "2"
        audio_out = ["-ac", channels, "-c:a", "aac", "-b:a", f"{int(s.audio_bitrate_k)}k", "-map_metadata", "0"]
        if keep and info["has_video"]:
            # The audio is already cut; the picture gets the same pieces and must be re-encoded
            vscript = os.path.join(workdir, "cut_video.txt")
            Path(vscript).write_text(cut_graph(keep, "v", "0:v") + f";\n[1:a]{final_audio_filter(measured, s)}[a]",
                                     encoding="utf-8")
            args = ["-i", input_path, "-i", clean_wav, "-filter_complex_script", vscript,
                    "-map", "[v]", "-map", "[a]"] + video_encode_args(s) + audio_out
        else:
            args = ["-i", input_path, "-i", clean_wav]
            if info["has_video"]:
                args += ["-map", "0:v:0", "-c:v", "copy"]
            args += ["-map", "1:a:0", "-af", final_audio_filter(measured, s)] + audio_out
        if Path(output_path).suffix.lower() in (".mp4", ".m4v", ".mov"):
            args += ["-movflags", "+faststart"]
        runner.run(args + [output_path], out_duration, cb)

        transcripts = []
        if ts.enabled:
            step("Transcriberen")
            transcripts = transcribe(runner, clean_wav, output_path, input_path, ts,
                                     offsets["Transcriberen"], progress, out_duration, workdir)
        if progress:
            progress(1.0)
        return output_path, transcripts
    except Cancelled:
        try:
            os.remove(output_path)
        except OSError:
            pass
        raise
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def transcribe(runner, clean_wav, output_path, input_path, ts: TranscribeSettings,
               span, progress, duration, workdir):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        runner.log(tr("faster-whisper is niet geïnstalleerd; transcriptie overgeslagen."))
        return []

    whisper_wav = os.path.join(workdir, "whisper.wav")
    runner.run(["-i", clean_wav, "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", whisper_wav])
    runner.log(tr("Whisper-model '{m}' laden (de eerste keer wordt het gedownload)…").format(m=ts.model))
    model = WhisperModel(ts.model, device="cpu", compute_type="int8")
    language = None if ts.language == "auto" else ts.language
    segments, info = model.transcribe(
        whisper_wav, language=language, beam_size=5, temperature=0.0,
        condition_on_previous_text=False, vad_filter=True,
    )
    runner.log(tr("Taal: {lang} ({p})").format(lang=info.language, p=f"{info.language_probability:.0%}"))

    base, weight = span
    lines, srt, count = [], [], 0
    for seg in segments:
        runner.check()
        text = seg.text.strip()
        if not text:
            continue
        count += 1
        if progress and duration:
            progress(base + weight * min(seg.end / duration, 1.0))
        if ts.timestamps:
            s_m, s_s = divmod(int(seg.start), 60)
            e_m, e_s = divmod(int(seg.end), 60)
            lines.append(f"[{s_m:02d}:{s_s:02d} - {e_m:02d}:{e_s:02d}] {text}")
        else:
            lines.append(text)
        srt.append(f"{count}\n{_srt_time(seg.start)} --> {_srt_time(seg.end)}\n{text}\n")

    stem = str(Path(output_path).with_suffix(""))
    header = [tr("Transcriptie van: {name}").format(name=Path(input_path).name),
              tr("Model: {m} | Taal: {lang} ({p})").format(m=ts.model, lang=info.language,
                                                           p=f"{info.language_probability:.2f}"),
              "-" * 50, ""]
    paths = [stem + "_transcript.txt"]
    with open(paths[0], "w", encoding="utf-8") as fh:
        fh.write("\n".join(header + lines).strip() + "\n")
    if ts.srt:
        paths.append(stem + ".srt")
        with open(paths[1], "w", encoding="utf-8") as fh:
            fh.write("\n".join(srt))
    runner.log(tr("Transcriptie: {n} segmenten → {files}").format(n=count, files=", ".join(Path(p).name for p in paths)))
    return paths
