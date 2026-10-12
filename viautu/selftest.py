"""Headless self-test for installed builds: `viautu-studio --selftest [report.json]`.

Checks every part that a packaged build can lose (FFmpeg, models, native libraries) on a generated
test file, writes a JSON report and exits with 0 when everything works. The release workflow runs it on
each platform after building.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from . import __version__


def _make_test_file(path):
    """12 s of a voice-like tone with noise and a black picture, using only FFmpeg's built-in encoders."""
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "lavfi", "-i", "sine=f=180:d=12:sample_rate=16000",
           "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.003:d=12:r=16000",
           "-f", "lavfi", "-i", "color=c=black:s=320x240:r=10:d=12",
           "-filter_complex", "[0:a]volume=0.05,tremolo=f=4:d=0.9[v];[v][1:a]amix=inputs=2:normalize=0[a]",
           "-map", "[a]", "-map", "2:v", "-c:v", "mpeg4", "-c:a", "aac", "-b:a", "64k", "-shortest", str(path)]
    from .engine import NO_WINDOW
    subprocess.run(cmd, check=True, capture_output=True, **NO_WINDOW)


def run(report_path=None):
    results = {"version": __version__, "python": sys.version.split()[0], "platform": sys.platform,
               "frozen": bool(getattr(sys, "frozen", False)), "checks": {}}
    ok = True

    def check(name, fn):
        nonlocal ok
        t = time.time()
        try:
            value = fn()
            results["checks"][name] = {"ok": True, "result": value, "seconds": round(time.time() - t, 2)}
        except Exception as e:
            ok = False
            results["checks"][name] = {"ok": False, "error": f"{e.__class__.__name__}: {e}",
                                       "trace": traceback.format_exc()[-1500:]}

    from . import analyzer, engine, quality
    from .settings import ChainSettings, TranscribeSettings

    with tempfile.TemporaryDirectory(prefix="viautu_selftest_") as tmp:
        src = Path(tmp) / "selftest.mp4"

        def ffmpeg_check():
            if not engine.ffmpeg_available():
                raise RuntimeError("ffmpeg/ffprobe not found")
            ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True,
                                 **engine.NO_WINDOW).stdout.splitlines()[0]
            return {"ffmpeg": shutil.which("ffmpeg"), "version": ver, "soxr": engine.has_soxr()}

        check("ffmpeg", ffmpeg_check)
        check("test_file", lambda: _make_test_file(src) or src.stat().st_size)

        def analysis_check():
            a = analyzer.analyze(src)
            s, findings = analyzer.recommend(a)
            return {"lufs": a.integrated_lufs, "vad": a.vad_method, "findings": len(findings),
                    "pre_gain_db": s.pre_gain_db}

        check("analysis", analysis_check)

        def rnnoise_check():
            models = engine.rnn_models_available()
            if "std" not in models:
                raise RuntimeError("RNNoise model missing")
            s = ChainSettings()
            s.denoise_mode = "rnn+fft"
            engine.FFmpegRunner().run(["-t", "3", "-i", str(src), "-map", "0:a:0", "-af", engine.chain_string(s),
                                       "-f", "null", "-"])
            return sorted(models)

        check("rnnoise", rnnoise_check)
        def dnsmos_check():
            if not quality.available():
                raise RuntimeError("DNSMOS model or onnxruntime missing")
            return quality.score_file(src)

        check("dnsmos", dnsmos_check)

        def export_check():
            out = Path(tmp) / "selftest_out.mp4"
            s = ChainSettings()
            s.pre_gain_db = 10
            engine.process_video(engine.FFmpegRunner(), src, out, s, TranscribeSettings())
            info = engine.probe(out)
            if not (info["has_audio"] and info["has_video"]):
                raise RuntimeError("output is missing a stream")
            return {"size": out.stat().st_size, "sample_rate": info["sample_rate"]}

        check("export", export_check)

        def whisper_check():
            import faster_whisper
            from faster_whisper.vad import get_speech_timestamps   # Silero VAD + onnxruntime
            asset = Path(faster_whisper.__file__).parent / "assets" / "silero_vad_v6.onnx"
            if not asset.is_file() and not any((Path(faster_whisper.__file__).parent / "assets").glob("*.onnx")):
                raise RuntimeError("Silero VAD model missing")
            return {"version": faster_whisper.__version__, "vad": get_speech_timestamps.__name__}

        check("faster_whisper", whisper_check)

        def qt_check():
            from PyQt6 import QtCore, QtMultimedia
            return {"pyqt": QtCore.PYQT_VERSION_STR, "multimedia": QtMultimedia.QMediaPlayer.__name__}

        check("qt", qt_check)

    results["ok"] = ok
    text = json.dumps(results, indent=2, default=str)
    if report_path:
        Path(report_path).write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else None))
