"""Automatic analysis of speech recordings and derivation of the best settings."""

import re
import subprocess
from dataclasses import dataclass, field

import numpy as np

from .dsp import speech_reference_db
from .engine import NO_WINDOW, decode_audio, probe
from .i18n import tr
from .settings import ChainSettings

MAX_ANALYSIS_SECONDS = 900      # longer files: first 15 minutes
BLOCK = 0.010                   # 10 ms analysis blocks
DIGITAL_SILENCE_DB = -100.0


@dataclass
class Finding:
    level: str      # "ok", "info", "warn", "bad"
    title: str
    detail: str


@dataclass
class Analysis:
    info: dict
    analysed_seconds: float = 0.0
    sample_rate: int = 0
    integrated_lufs: float = None
    loudness_range: float = None
    true_peak_db: float = None
    speech_level_db: float = None
    noise_level_db: float = None
    snr_db: float = None
    speech_ratio: float = 0.0
    digital_silence_ratio: float = 0.0
    speech_spread_db: float = 0.0
    f0_hz: float = None
    f0_low_hz: float = None
    bandwidth_hz: float = 0.0
    hum_freq: int = None
    hum_harmonics: int = 0
    hum_prominence_db: float = 0.0
    clipping_ratio: float = 0.0
    transient_count: int = 0
    transient_over_db: float = 0.0
    speech_peak_db: float = None
    mud_excess_db: float = 0.0
    mud_freq: float = 400.0
    presence_deficit_db: float = 0.0
    presence_freq: float = 2500.0
    boom_excess_db: float = 0.0
    air_deficit_db: float = 0.0
    sibilance_excess_db: float = 0.0
    rumble_db: float = -40.0
    vad_method: str = ""
    # For the graphical display
    env_rms_db: np.ndarray = None
    env_peak: np.ndarray = None
    speech_segments: list = field(default_factory=list)
    spec_freqs: np.ndarray = None
    speech_psd_db: np.ndarray = None
    noise_psd_db: np.ndarray = None
    preview_start: float = 0.0
    noise_sample: tuple = None        # (start, length) of the best pause for the noise print
    findings: list = field(default_factory=list)


def _db(power):
    return 10 * np.log10(np.maximum(power, 1e-20))


def _power_mean_db(db_values):
    if len(db_values) == 0:
        return None
    return float(_db(np.mean(10 ** (np.asarray(db_values) / 10))))


def measure_ebur128(path, max_seconds):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-t", str(max_seconds), "-i", str(path),
           "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", **NO_WINDOW).stderr
    summary = out[out.rfind("Summary:"):]

    def grab(pattern):
        m = re.search(pattern, summary)
        if not m:
            return None
        try:
            v = float(m.group(1))
            return v if np.isfinite(v) else None
        except ValueError:
            return None

    return grab(r"I:\s*(-?[\d.]+|-inf)\s*LUFS"), grab(r"LRA:\s*(-?[\d.]+)\s*LU"), grab(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS")


def _vad_segments(x16):
    """Speech segments in seconds. Silero VAD (via faster-whisper) with an energy-based fallback."""
    if len(x16) < 1600:
        return [], "geen"
    blk = 160
    n = len(x16) // blk
    rms = np.sqrt(np.mean(x16[: n * blk].reshape(n, blk) ** 2, axis=1) + 1e-20)
    loud = np.percentile(rms, 95)
    gain = min(0.1 / max(loud, 1e-9), 10 ** (60 / 20))        # p95 → -20 dBFS
    xn = np.clip(x16 * gain, -1.0, 1.0).astype(np.float32)
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        opts = VadOptions(threshold=0.4, min_speech_duration_ms=150,
                          min_silence_duration_ms=250, speech_pad_ms=80)
        ts = get_speech_timestamps(xn, opts)
        return [(t["start"] / 16000.0, t["end"] / 16000.0) for t in ts], "Silero (neuraal)"
    except Exception:
        pass
    # Fallback: energy above the noise level
    db = _db(rms ** 2) + _db(gain ** 2)
    active = db > max(np.percentile(db, 20) + 12, -60)
    segs, start = [], None
    for i, a in enumerate(np.convolve(active, np.ones(15), "same") > 3):
        if a and start is None:
            start = i
        elif not a and start is not None:
            segs.append((start * 0.01, i * 0.01))
            start = None
    if start is not None:
        segs.append((start * 0.01, n * 0.01))
    return segs, "energie"


def _welch(x, sr, nfft, select, batch=256, median=False):
    """Power spectral density over the segments for which select(start, end) is true.

    median=True averages robustly, so short clicks and bangs do not dominate (noise floor).
    """
    hop = nfft // 2
    win = np.hanning(nfft).astype(np.float32)
    scale = 1.0 / (sr * np.sum(win ** 2))
    starts = [s for s in range(0, max(len(x) - nfft, 0) + 1, hop) if select(s, s + nfft)]
    if not starts:
        return None, 0
    if median:
        starts = starts[:: max(1, len(starts) // 400)]
        idx = np.asarray(starts)[:, None] + np.arange(nfft)[None, :]
        power = np.abs(np.fft.rfft(x[idx] * win, axis=1)) ** 2
        psd = np.median(power, axis=0) / np.log(2) * scale   # median → mean (chi-squared correction)
    else:
        acc = np.zeros(nfft // 2 + 1)
        for i in range(0, len(starts), batch):
            idx = np.asarray(starts[i:i + batch])[:, None] + np.arange(nfft)[None, :]
            acc += np.sum(np.abs(np.fft.rfft(x[idx] * win, axis=1)) ** 2, axis=0)
        psd = acc / len(starts) * scale
    psd[1:-1] *= 2
    return psd, len(starts)


def _smooth_octave(freqs, psd_db, grid, fraction=12):
    out = np.full(len(grid), np.nan)
    p = 10 ** (psd_db / 10)
    for i, fc in enumerate(grid):
        lo, hi = fc * 2 ** (-0.5 / fraction), fc * 2 ** (0.5 / fraction)
        sel = (freqs >= lo) & (freqs <= hi)
        if not np.any(sel):
            sel = [int(np.argmin(np.abs(freqs - fc)))]
        out[i] = _db(np.mean(p[sel]))
    return out


def _estimate_f0(x16, speech_mask_10ms, level_db, min_level):
    frame, hop = 640, 320
    lag_lo, lag_hi = 16000 // 400, 16000 // 70
    f0s = []
    n = (len(x16) - frame) // hop
    if n <= 0:
        return None
    win = np.hanning(frame)
    candidates = []
    for i in range(n):
        b = (i * hop + frame // 2) // 160
        if b < len(speech_mask_10ms) and speech_mask_10ms[b] and level_db[b] > min_level:
            candidates.append(i)
    candidates = candidates[:: max(1, len(candidates) // 1500)]
    for i in candidates:
        seg = x16[i * hop: i * hop + frame] * win
        spec = np.fft.rfft(seg, 2 * frame)
        ac = np.fft.irfft(np.abs(spec) ** 2)[:frame]
        if ac[0] <= 0:
            continue
        ac /= ac[0]
        lag = lag_lo + int(np.argmax(ac[lag_lo:lag_hi]))
        if ac[lag] > 0.45:
            f0s.append(16000.0 / lag)
    if len(f0s) < 10:
        return None, None
    # Median for display, 15th percentile = lowest voice (for the low cut)
    return float(np.median(f0s)), float(np.percentile(f0s, 15))


def _hum(x16, sr=16000):
    seg = x16[: sr * 120]
    nfft = 16384
    if len(seg) < nfft:
        return None, 0, 0.0
    psd, _ = _welch(seg, sr, nfft, lambda a, b: True, batch=64)
    if psd is None:
        return None, 0, 0.0
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    pdb = _db(psd)

    def prominence(f):
        peak = np.max(pdb[(freqs > f - 1.5) & (freqs < f + 1.5)])
        around = pdb[((freqs > f - 14) & (freqs < f - 4)) | ((freqs > f + 4) & (freqs < f + 14))]
        return peak - np.median(around)

    best = (None, 0, 0.0)
    for base in (50, 60):
        proms = [prominence(base * k) for k in range(1, 7)]
        score = max(proms[:3])
        if score > 12 and score > best[2]:
            last = max(k for k, p in enumerate(proms, 1) if p > 6)
            best = (base, max(2, last), float(score))
    return best


def _best_pause(segments, duration, level, silent, margin=0.15, min_len=0.4, max_len=2.0):
    """Longest gap between speech fragments with real background noise, as (start, length)."""
    edges = [0.0] + [t for seg in segments for t in seg] + [duration]
    best = None
    for i in range(0, len(edges) - 1, 2):
        start, end = edges[i] + margin, edges[i + 1] - margin
        if end - start < min_len:
            continue
        b0, b1 = int(start / BLOCK), int(end / BLOCK)
        if b1 <= b0 or np.mean(silent[b0:b1]) > 0.1:
            continue
        if best is None or end - start > best[1]:
            best = (start, end - start)
    if best is None:
        return None
    start, length = best
    return (round(start, 3), round(min(length, max_len), 3))


def analyze(path, progress=None):
    def step(frac):
        if progress:
            progress(frac)

    info = probe(path)
    if not info["has_audio"]:
        raise RuntimeError(tr("Dit bestand bevat geen audiospoor."))
    a = Analysis(info=info)
    sr = int(min(max(info["sample_rate"] or 48000, 8000), 48000))
    a.sample_rate = sr
    step(0.05)

    a.integrated_lufs, a.loudness_range, a.true_peak_db = measure_ebur128(path, MAX_ANALYSIS_SECONDS)
    step(0.2)
    x = decode_audio(path, sr, duration=MAX_ANALYSIS_SECONDS)
    x16 = decode_audio(path, 16000, duration=MAX_ANALYSIS_SECONDS)
    a.analysed_seconds = len(x) / sr
    if len(x) < sr // 2:
        raise RuntimeError(tr("Audiospoor is te kort om te analyseren."))
    step(0.35)

    # Levels per 10 ms
    blk = int(sr * BLOCK)
    nb = len(x) // blk
    blocks = x[: nb * blk].reshape(nb, blk)
    level = _db(np.mean(blocks.astype(np.float64) ** 2, axis=1))
    peak = np.max(np.abs(blocks), axis=1)
    a.env_rms_db = level.astype(np.float32)
    a.env_peak = peak.astype(np.float32)

    # Speech detection
    segs, a.vad_method = _vad_segments(x16)
    a.speech_segments = segs
    mask = np.zeros(nb, dtype=bool)
    for s, e in segs:
        mask[int(s / BLOCK): int(e / BLOCK) + 1] = True
    step(0.55)

    silent = level < DIGITAL_SILENCE_DB
    a.digital_silence_ratio = float(np.mean(silent))
    a.speech_ratio = float(np.mean(mask))

    # Speech level (active speech level, simplified ITU P.56)
    sp = level[mask & ~silent]
    if len(sp) > 20:
        top = np.percentile(sp, 90)
        a.speech_level_db = _power_mean_db(sp[sp > top - 30])
        speech_peak_db = 20 * np.log10(np.maximum(np.percentile(peak[mask & ~silent], 97), 1e-9))
        # Spread between sentences/speakers: levels per 0.5 s with mostly speech
        w = 50
        levels = []
        for i in range(0, nb - w, w // 2):
            if np.mean(mask[i:i + w]) > 0.6:
                levels.append(_power_mean_db(level[i:i + w][~silent[i:i + w]] if np.any(~silent[i:i + w]) else [-120]))
        if len(levels) >= 4:
            a.speech_spread_db = float(np.percentile(levels, 90) - np.percentile(levels, 10))
    else:
        speech_peak_db = 20 * np.log10(max(float(np.max(peak)), 1e-9))
    a.speech_peak_db = float(speech_peak_db)

    # Noise level: non-speech, not digitally silent, not directly next to speech
    near = np.convolve(mask.astype(float), np.ones(21), "same") > 0
    noise_blocks = level[~near & ~silent]
    if len(noise_blocks) >= 30:
        a.noise_level_db = float(np.median(noise_blocks))
    elif np.mean(~silent) > 0.5:
        a.noise_level_db = float(np.percentile(level[~silent], 10))
    if a.speech_level_db is not None and a.noise_level_db is not None:
        a.snr_db = a.speech_level_db - a.noise_level_db

    # Bangs/clicks above the speech level
    peak_db = 20 * np.log10(np.maximum(peak, 1e-9))
    hot = np.where(peak_db > speech_peak_db + 6)[0]
    if len(hot):
        groups = np.split(hot, np.where(np.diff(hot) > 10)[0] + 1)
        a.transient_count = len(groups)
        a.transient_over_db = float(np.max(peak_db[hot]) - speech_peak_db)

    # Clipping: runs of ≥3 samples at the maximum amplitude
    xmax = float(np.max(np.abs(x)))
    if xmax > 0.89:
        hits = np.abs(x) >= xmax * 0.985
        runs = np.convolve(hits.astype(np.int8), np.ones(3, dtype=np.int8), "valid") == 3
        a.clipping_ratio = float(np.sum(runs)) / len(x)
    step(0.65)

    # Spectra of speech and noise
    nfft = int(2 ** np.ceil(np.log2(sr / 4)))
    blk_of = lambda smp: smp // blk   # noqa: E731
    speech_psd, n_sp = _welch(x, sr, nfft, lambda s, e: np.mean(mask[blk_of(s):blk_of(e)]) > 0.6)
    noise_psd, n_no = _welch(
        x, sr, nfft,
        lambda s, e: not np.any(near[blk_of(s):blk_of(e)]) and np.mean(silent[blk_of(s):blk_of(e)]) < 0.2,
        median=True)
    if speech_psd is None:
        speech_psd, _ = _welch(x, sr, nfft, lambda s, e: True)
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    grid = np.logspace(np.log10(20), np.log10(sr / 2 * 0.98), 320)
    a.spec_freqs = grid
    a.speech_psd_db = _smooth_octave(freqs, _db(speech_psd), grid)
    a.noise_psd_db = _smooth_octave(freqs, _db(noise_psd), grid) if noise_psd is not None and n_no >= 4 else None
    step(0.8)

    # Bandwidth: highest frequency that still has speech content
    core = (grid > 200) & (grid < 1000)
    ref_level = np.nanmax(a.speech_psd_db[core]) if np.any(core) else np.nanmax(a.speech_psd_db)
    has_content = a.speech_psd_db > ref_level - 55
    if a.noise_psd_db is not None:
        has_content &= a.speech_psd_db > a.noise_psd_db + 4
    above = np.where(has_content & (grid > 1000))[0]
    a.bandwidth_hz = float(grid[above[-1]]) if len(above) else float(sr / 2)
    a.bandwidth_hz = min(a.bandwidth_hz, sr / 2)

    # Tonal balance relative to the standard speech spectrum
    centers = np.array([100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250,
                        1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000], dtype=float)
    usable = centers < min(a.bandwidth_hz * 0.92, sr / 2 * 0.9)
    ours = np.interp(np.log10(centers), np.log10(grid), a.speech_psd_db)
    dev = ours - speech_reference_db(centers)
    core = usable & (centers >= 250) & (centers <= 2500)
    if np.any(core):
        dev = dev - np.mean(dev[core])

        def pick(lo, hi, fn):
            sel = usable & (centers >= lo) & (centers <= hi)
            if not np.any(sel):
                return 0.0, (lo + hi) / 2
            idx = np.where(sel)[0]
            j = idx[fn(dev[idx])]
            return float(dev[j]), float(centers[j])

        mud, a.mud_freq = pick(200, 630, np.argmax)
        a.mud_excess_db = max(mud, 0.0)
        pres, a.presence_freq = pick(1000, 4000, np.argmin)
        a.presence_deficit_db = max(-pres, 0.0)
        boom, _ = pick(100, 160, np.argmax)
        a.boom_excess_db = max(boom, 0.0)
        if a.bandwidth_hz > 8000:
            air, _ = pick(5000, 10000, np.argmin)
            a.air_deficit_db = max(-air, 0.0)
            sib, _ = pick(5000, 8000, np.argmax)
            a.sibilance_excess_db = max(sib, 0.0)

    low = (grid > 20) & (grid < 80)
    body = (grid > 150) & (grid < 400)
    if np.any(low) and np.any(body):
        src = a.noise_psd_db if a.noise_psd_db is not None else a.speech_psd_db
        a.rumble_db = float(np.nanmean(src[low]) - np.nanmean(a.speech_psd_db[body]))

    a.f0_hz, a.f0_low_hz = _estimate_f0(x16, mask, level, (a.speech_level_db or -60) - 15)
    a.hum_freq, a.hum_harmonics, a.hum_prominence_db = _hum(x16)

    # Noise print: the longest pause that holds real (not digitally silent) background noise
    a.noise_sample = _best_pause(segs, a.analysed_seconds, level, silent)

    # Best preview excerpt: the 15 s with the most speech
    win = int(15 / BLOCK)
    if nb > win:
        density = np.convolve(mask.astype(float), np.ones(win), "valid")
        a.preview_start = float(np.argmax(density) * BLOCK)
    step(1.0)
    return a


def _clamp(v, lo, hi):
    return float(min(max(v, lo), hi))


def _mmss(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def _t(template, **kw):
    return tr(template).format(**kw)


def recommend(a: Analysis):
    """Derives settings from the analysis. Returns (ChainSettings, findings) in the current language."""
    s = ChainSettings()
    F = []
    info = a.info

    # --- Source
    sr, br = info.get("sample_rate", 0), info.get("audio_bitrate", 0)
    if sr and sr <= 16000:
        F.append(Finding("warn", _t("Telefoonkwaliteit ({k} kHz)", k=f"{sr / 1000:g}"),
                         _t("Alles boven {n} kHz ontbreekt in de opname. De verstaanbaarheid moet uit het bereik "
                            "onder {n} kHz komen; de EQ is daarop afgestemd.", n=f"{sr / 2000:g}")))
    if br and br < 48000:
        F.append(Finding("info", _t("Lage audiobitrate ({k} kbit/s)", k=br // 1000),
                         tr("Sterke codec-compressie. Ruisonderdrukking blijft voorzichtig om artefacten niet "
                            "te versterken.")))
    if a.analysed_seconds + 1 < (info.get("duration") or 0):
        F.append(Finding("info", tr("Gedeeltelijke analyse"),
                         _t("Analyse gebaseerd op de eerste {m} minuten.", m=f"{a.analysed_seconds / 60:.0f}")))

    # --- Level and gain
    speech = a.speech_level_db if a.speech_level_db is not None else (a.integrated_lufs or -30) - 3
    s.pre_gain_db = round(_clamp(-24.0 - speech, -12.0, 48.0), 1)
    if a.integrated_lufs is not None:
        lvl = "bad" if a.integrated_lufs < -35 else "warn" if a.integrated_lufs < -24 else "ok"
        F.append(Finding(lvl, _t("Luidheid {v} LUFS", v=f"{a.integrated_lufs:.1f}"),
                         _t("Normaal voor spraak is −16 LUFS. Ingangsversterking {g} dB, daarna eindnormalisatie "
                            "naar {t} LUFS.", g=f"{s.pre_gain_db:+.1f}", t=f"{s.target_lufs:.0f}")))

    # --- Speech
    if not a.speech_segments:
        F.append(Finding("bad", tr("Geen spraak gevonden"),
                         tr("De analyse vond geen duidelijke spraak; instellingen zijn generiek.")))
    else:
        F.append(Finding("info", _t("Spraak in {p} van de tijd", p=f"{a.speech_ratio:.0%}"),
                         _t("{n} spraakfragmenten gedetecteerd ({m}).", n=len(a.speech_segments),
                            m=tr(a.vad_method))))

    noise_after = a.noise_level_db + s.pre_gain_db if a.noise_level_db is not None else None

    # --- Noise
    snr = round(a.snr_db) if a.snr_db is not None else None   # classify on the value that is displayed
    snr_txt = f"{snr:.0f}" if snr is not None else ""
    if a.digital_silence_ratio > 0.15:
        F.append(Finding("info", tr("Pauzes zijn digitaal stil"),
                         _t("{p} van de opname is volledig stil (codec-ruisonderdrukking). Er is weinig echte "
                            "achtergrondruis te meten.", p=f"{a.digital_silence_ratio:.0%}")))
    if snr is None or snr >= 35:
        s.denoise_mode = "off" if (snr is None or snr >= 40) else "fft"
        s.fft_reduction_db = 6.0
        title = tr("Weinig achtergrondruis") + (f" (SNR {snr_txt} dB)" if snr is not None else "")
        F.append(Finding("ok", title, tr("Ruisonderdrukking uit, om stemmen niet aan te tasten.")
                         if s.denoise_mode == "off" else tr("Ruisonderdrukking licht (6 dB).")))
    elif snr >= 25:
        s.denoise_mode, s.fft_reduction_db = "fft", 10.0
        F.append(Finding("ok", _t("Lichte ruis (SNR {v} dB)", v=snr_txt), tr("Spectrale ruisonderdrukking 10 dB.")))
    elif snr >= 18:
        s.denoise_mode, s.fft_reduction_db = "fft", 14.0
        F.append(Finding("warn", _t("Merkbare ruis (SNR {v} dB)", v=snr_txt), tr("Spectrale ruisonderdrukking 14 dB.")))
    elif snr >= 12:
        # Measured on a phone recording (SNR 16): neural + spectral with a noise print removed 23 dB
        # more noise than spectral alone and scored best on DNSMOS.
        s.denoise_mode, s.rnn_mix, s.fft_reduction_db = "rnn+fft", 0.85, 10.0
        F.append(Finding("warn", _t("Veel ruis (SNR {v} dB)", v=snr_txt),
                         tr("Neurale (RNNoise 85%) + spectrale ruisonderdrukking (10 dB).")))
    else:
        s.denoise_mode, s.rnn_mix, s.fft_reduction_db = "rnn+fft", 1.0, 12.0
        F.append(Finding("bad", _t("Zeer veel ruis (SNR {v} dB)", v=snr_txt),
                         tr("Neurale + spectrale ruisonderdrukking. Volledig herstel is niet altijd mogelijk.")))
    if br and br < 48000 and s.denoise_mode == "fft" and (snr is None or snr >= 18):
        # Heavily compressed audio: the 'noise' is mostly codec artefacts. Filtering gains little
        # and can damage the voice; AI tuning can still switch it on.
        s.denoise_mode = "off"
        F[-1] = Finding(F[-1].level, F[-1].title,
                        tr("Ruisonderdrukking uit: de 'ruis' is hier vooral codec-artefact. Filteren levert weinig "
                           "op en kan de stem aantasten."))
    elif br and br < 48000:
        s.fft_reduction_db = min(s.fft_reduction_db, 9.0)
    s.fft_smoothing = 8
    if a.noise_sample:
        s.noise_sample_start, s.noise_sample_len = a.noise_sample
        s.noise_print = True
        if s.denoise_mode in ("fft", "rnn+fft"):
            F.append(Finding("info", _t("Ruisprofiel geleerd uit een pauze op {t}", t=_mmss(a.noise_sample[0])),
                             _t("{d} s achtergrond zonder spraak: de spectrale ruisonderdrukking weet daardoor precies "
                                "welke ruis weg moet.", d=f"{a.noise_sample[1]:.1f}")))
    else:
        s.noise_print = False
    if noise_after is not None:
        s.noise_floor_db = round(_clamp(noise_after, -80, -20), 1)
        if snr is not None and snr < 25 and s.denoise_mode != "off":
            s.gate_enabled = True
            s.gate_threshold_db = round(noise_after + min(snr * 0.35, 8), 1)
            s.gate_range_db = round(_clamp(6 + (25 - snr) * 0.4, 6, 12), 1)

    # --- Low end
    if a.f0_hz:
        s.highpass_hz = round(_clamp(a.f0_low_hz * 0.8, 70, 130))
        F.append(Finding("info", _t("Grondtoon stemmen ≈ {lo}–{hi} Hz", lo=f"{a.f0_low_hz:.0f}", hi=f"{a.f0_hz:.0f}"),
                         _t("Laagafsnijding op {hp} Hz, onder de laagste stem: haalt dreun weg zonder stemmen dun "
                            "te maken.", hp=f"{s.highpass_hz:.0f}")))
    else:
        s.highpass_hz = 90
    if a.rumble_db > -12:
        s.highpass_hz = max(s.highpass_hz, 120)
        s.highpass_steep = True
        F.append(Finding("warn", tr("Laagfrequent gerommel"),
                         tr("Steile laagafsnijding (24 dB/oct) tegen wind/motor/handling.")))
    if a.hum_freq:
        s.hum_enabled, s.hum_freq, s.hum_harmonics = True, a.hum_freq, min(a.hum_harmonics, 6)
        F.append(Finding("warn", _t("Netbrom op {f} Hz (+{p} dB)", f=a.hum_freq, p=f"{a.hum_prominence_db:.0f}"),
                         _t("Notch-filters op {f} Hz en {n} harmonischen.", f=a.hum_freq, n=s.hum_harmonics - 1)))

    # --- Tone
    bands = s.eq_bands
    bw = a.bandwidth_hz
    bands[0].gain = -round(_clamp(a.boom_excess_db * 0.4, 0, 4), 1) if a.boom_excess_db > 4 else 0.0
    bands[1].freq = _clamp(a.mud_freq, 200, 700)
    bands[1].gain = -round(_clamp(a.mud_excess_db * 0.6, 0, 6), 1) if a.mud_excess_db > 1.5 else 0.0
    bands[1].q = 1.4
    pres_max = min(4000.0, bw * 0.8)
    bands[2].freq = round(_clamp(a.presence_freq, 1500, max(pres_max, 1600)))
    bands[2].gain = round(_clamp(a.presence_deficit_db * 0.6, 1.5, 9), 1)
    bands[2].q = 0.9 if a.presence_deficit_db > 8 else 1.2
    if a.presence_deficit_db > 4:
        F.append(Finding("warn" if a.presence_deficit_db < 10 else "bad",
                         _t("Dof/gedempt (−{d} dB medeklinkers)", d=f"{a.presence_deficit_db:.0f}"),
                         _t("Het bereik 1–4 kHz (medeklinkers, verstaanbaarheid) ligt {d} dB onder normale spraak "
                            "→ presence {g} dB rond {f} Hz.", d=f"{a.presence_deficit_db:.0f}",
                            g=f"{bands[2].gain:+.1f}", f=f"{bands[2].freq:.0f}")))
    if bands[1].gain < 0:
        F.append(Finding("info", _t("Modderig rond {f} Hz (+{d} dB)", f=f"{bands[1].freq:.0f}",
                                    d=f"{a.mud_excess_db:.0f}"),
                         _t("Correctie {g} dB voor een strakkere, minder 'kartonnen' klank.",
                            g=f"{bands[1].gain:+.1f}")))
    if bw >= 8000:
        bands[3].freq = 6000
        bands[3].gain = round(_clamp(a.air_deficit_db * 0.5, 0, 4), 1)
    else:
        bands[3].gain = 0.0
        bands[3].enabled = False
        F.append(Finding("info", _t("Bandbreedte ≈ {k} kHz", k=f"{bw / 1000:.1f}"),
                         tr("Geen hoge tonen aanwezig: hoog-shelf uit. Exciter (bij 'Kleur') kan kunstmatige "
                            "helderheid toevoegen; standaard uit.")))
    if a.sibilance_excess_db > 4 and bw > 7000:
        s.deesser_enabled = True
        s.deesser_intensity = round(_clamp(0.25 + a.sibilance_excess_db * 0.04, 0.25, 0.7), 2)
        F.append(Finding("info", tr("Scherpe s-klanken"), _t("De-esser {p}.", p=f"{s.deesser_intensity:.0%}")))

    # --- Dynamics
    speech_peak_after = (a.speech_peak_db or -20) + s.pre_gain_db
    s.limiter_ceiling_db = round(_clamp(speech_peak_after + 3, -14, -1), 1)
    if a.transient_count:
        F.append(Finding("warn" if a.transient_over_db > 10 else "info",
                         _t("{n}× knal/tik (tot +{d} dB boven spraak)", n=a.transient_count,
                            d=f"{a.transient_over_db:.0f}"),
                         _t("Piekbegrenzer op {c} dBFS houdt knallen in toom, zodat de leveler de stemmen niet "
                            "wegdrukt.", c=f"{s.limiter_ceiling_db:.0f}")))
    s.comp_threshold_db = -28.0
    s.comp_ratio = round(2.5 + _clamp(a.speech_spread_db / 6, 0, 2), 1)
    s.leveler_mode = "dynaudnorm"
    s.leveler_strength = round(_clamp(30 + a.speech_spread_db * 4, 25, 85))
    if noise_after is not None:
        s.leveler_threshold_db = round(_clamp(noise_after + 12, -70, -38), 1)
    else:
        s.leveler_threshold_db = -60.0
    lvl = "warn" if a.speech_spread_db > 10 else "ok"
    F.append(Finding(lvl, _t("Volumeverschil tussen stemmen: {d} dB", d=f"{a.speech_spread_db:.0f}"),
                     _t("Compressor {r}:1 en leveler {p}% maken verre en dichtbije stemmen even luid; stiltes "
                        "worden niet opgepompt.", r=f"{s.comp_ratio:g}", p=f"{s.leveler_strength:.0f}")))

    if a.clipping_ratio > 1e-4:
        s.declip = True
        F.append(Finding("bad", tr("Oversturing (clipping)"),
                         _t("{p} van de samples is afgekapt → declipper aan.", p=f"{a.clipping_ratio:.2%}")))

    # --- Export
    s.mono = True
    s.output_channels = "mono" if info.get("channels", 1) == 1 else "stereo"
    s.audio_bitrate_k = 128 if s.output_channels == "mono" else 192
    return s, F


LEVEL_FIELDS = ("pre_gain_db", "limiter_ceiling_db", "leveler_threshold_db", "noise_floor_db", "gate_threshold_db",
                "noise_sample_start", "noise_sample_len")


def adapt_levels(base: ChainSettings, rec: ChainSettings):
    """Tonal choices from `base`, but every level-dependent value from this file's recommendation."""
    s = base.copy()
    for name in LEVEL_FIELDS:
        setattr(s, name, getattr(rec, name))
    return s
