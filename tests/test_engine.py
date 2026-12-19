import subprocess
from pathlib import Path

import pytest

from conftest import ebur128_lufs, needs_ffmpeg
from viautu import engine
from viautu.settings import PRESETS, ChainSettings, TranscribeSettings


def run_chain(chain):
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=1:sample_rate=8000",
           "-af", chain, "-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(engine.MODELS_DIR))


def everything_on():
    s = ChainSettings()
    s.pre_gain_db = 20
    s.declip = s.declick = s.hum_enabled = s.gate_enabled = True
    s.highpass_steep = s.lowpass_enabled = True
    s.deesser_enabled = s.exciter_enabled = True
    for b in s.eq_bands:
        b.gain = 3.0
    return s


@needs_ffmpeg
@pytest.mark.parametrize("variant", ["default", "everything", "rnn", "rnn+fft", "off", "speechnorm", "no_leveler",
                                     "mastering"]
                         + [f"preset:{n}" for n in PRESETS])
def test_chain_is_valid_ffmpeg(variant):
    s = ChainSettings()
    if variant == "everything":
        s = everything_on()
    elif variant in ("rnn", "rnn+fft", "off"):
        s.denoise_mode = variant
    elif variant == "speechnorm":
        s.leveler_mode = "speechnorm"
    elif variant == "no_leveler":
        s.leveler_mode = "off"
        s.comp_enabled = s.limiter_enabled = False
    elif variant == "mastering":
        s.master_enabled = True
        s.master_tilt_db, s.master_multiband, s.master_warmth = -2.0, 60.0, 40.0
    elif variant.startswith("preset:"):
        s = PRESETS[variant.split(":", 1)[1]]()
    res = run_chain(engine.chain_string(s))
    assert res.returncode == 0, res.stderr


def test_default_output_path():
    assert engine.default_output_path("/a/clip.MP4") == "/a/clip_verbeterd.mp4"
    assert engine.default_output_path("/a/clip.mov").endswith("clip_verbeterd.mov")
    assert engine.default_output_path("/a/clip.avi").endswith("clip_verbeterd.mkv")   # stream-copy safe


@needs_ffmpeg
def test_probe(demo_file):
    info = engine.probe(demo_file)
    assert info["has_audio"] and info["has_video"]
    assert info["sample_rate"] == 8000 and info["channels"] == 1


@needs_ffmpeg
def test_process_video_reaches_target_loudness(demo_file, tmp_path):
    out = tmp_path / "out.mp4"
    s = ChainSettings()
    s.pre_gain_db = 20
    path, transcripts = engine.process_video(engine.FFmpegRunner(), demo_file, out, s, TranscribeSettings())
    assert Path(path).exists() and transcripts == []
    info = engine.probe(path)
    assert info["has_video"] and info["sample_rate"] == 48000
    assert ebur128_lufs(path) == pytest.approx(-16.0, abs=1.5)


@needs_ffmpeg
def test_refuses_to_overwrite_input(demo_file):
    with pytest.raises(RuntimeError):
        engine.process_video(engine.FFmpegRunner(), demo_file, demo_file, ChainSettings(), TranscribeSettings())


@needs_ffmpeg
def test_preview_renders_two_files(demo_file, tmp_path):
    a, b = engine.render_preview(engine.FFmpegRunner(), demo_file, 2.0, 6.0, ChainSettings(), str(tmp_path))
    assert Path(a).exists() and Path(b).exists()


@needs_ffmpeg
def test_chain_latency_is_compensated(demo_file, tmp_path):
    """The noise filters delay the sound by up to ~36 ms; the graph must shift it back."""
    s = ChainSettings()
    s.denoise_mode = "rnn+fft"
    s.leveler_mode, s.comp_enabled, s.limiter_enabled = "off", False, False
    a, b = engine.render_preview(engine.FFmpegRunner(), demo_file, 2.0, 8.0, s, str(tmp_path))
    xa, xb = engine.decode_audio(a, 16000), engine.decode_audio(b, 16000)
    n = min(len(xa), len(xb))
    import numpy as np
    c = np.correlate(xb[:n], xa[400:n - 400], "valid")
    assert abs(int(np.argmax(c)) - 400) <= 8          # within 0.5 ms


@needs_ffmpeg
def test_noise_print_and_monitor(demo_file, tmp_path):
    from viautu import analyzer
    a = analyzer.analyze(demo_file)
    s, _ = analyzer.recommend(a)
    s.denoise_mode = "fft"
    assert a.noise_sample and engine.noise_print_active(s)
    for monitor in (False, True):
        _, proc = engine.render_preview(engine.FFmpegRunner(), demo_file, 1.0, 6.0, s, str(tmp_path), monitor=monitor)
        assert engine.probe(proc)["duration"] == pytest.approx(6.0, abs=0.05)


def test_cut_ranges():
    assert engine.normalize_cuts([(5, 3), (2, 4), (10, 12)], 11) == [(2, 5), (10, 11)]
    assert engine.keep_segments([(2, 5)], 10) == [(0.0, 2), (5, 10)]
    assert engine.keep_segments([], 10) == [(0.0, 10)]


@needs_ffmpeg
def test_export_with_cuts(demo_file, tmp_path):
    out = tmp_path / "cut.mp4"
    engine.process_video(engine.FFmpegRunner(), demo_file, out, ChainSettings(), TranscribeSettings(),
                         cuts=[(2.0, 5.0), (10.0, 11.5)])
    info = engine.probe(out)
    assert info["has_video"] and info["video_codec"] in ("h264", "mpeg4")
    assert info["duration"] == pytest.approx(engine.probe(demo_file)["duration"] - 4.5, abs=0.15)
