import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Never touch the user's real settings, and run without a display
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="viautu_test_cfg_")

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is missing")


@pytest.fixture(autouse=True)
def dutch_by_default():
    from viautu import i18n
    i18n.set_language("nl")
    yield
    i18n.set_language("nl")


@pytest.fixture(scope="session")
def demo_file(tmp_path_factory):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is missing")
    from tools.make_demo import has_flite, make_demo
    if not has_flite():
        pytest.skip("FFmpeg was built without libflite")
    return str(make_demo(tmp_path_factory.mktemp("demo") / "demo.mp4"))


@pytest.fixture(scope="session")
def demo_analysis(demo_file):
    from viautu import analyzer
    return analyzer.analyze(demo_file)


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


def ebur128_lufs(path):
    out = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-i", str(path), "-map", "0:a:0",
                          "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    summary = out[out.rfind("Summary:"):]
    for line in summary.splitlines():
        if line.strip().startswith("I:"):
            return float(line.split()[1])
    return None
