"""Recording (levels, WAV), projects (save and reopen), system check and light mode."""

import json
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from viautu import recorder, syscheck

ROOT = Path(__file__).resolve().parent.parent


def test_block_levels():
    x = np.sin(np.linspace(0, 200, 4800)).astype(np.float32) * 0.5
    peak, rms, clipped = recorder.block_levels(x)
    assert peak == pytest.approx(-6.02, abs=0.1) and rms == pytest.approx(-9.03, abs=0.2) and not clipped
    assert recorder.block_levels(np.ones(10, np.float32))[2] is True
    assert recorder.block_levels(np.zeros(0, np.float32))[0] == -120.0


def test_sample_formats():
    raw = np.array([0, 16384, -32768], dtype=np.int16).tobytes()
    assert np.allclose(recorder.to_float(raw, "int16"), [0, 0.5, -1.0])
    raw = np.array([0.25, -0.5], dtype=np.float32).tobytes()
    assert np.allclose(recorder.to_float(raw, "float"), [0.25, -0.5])


def test_wav_writer(tmp_path):
    w = recorder.WavWriter(tmp_path / "r.wav", 48000, 1)
    w.write(np.zeros(48000, np.float32))
    w.write(np.full(24000, 2.0, np.float32))            # out of range: clipped, not wrapped
    assert w.close() == pytest.approx(1.5)
    with wave.open(str(tmp_path / "r.wav")) as f:
        assert f.getframerate() == 48000 and f.getnframes() == 72000 and f.getsampwidth() == 2
        tail = np.frombuffer(f.readframes(72000), "<i2")[-10:]
    assert np.all(tail == 32767)


def test_syscheck_report():
    r = syscheck.run(bench=False)
    assert r.checks and r.level in ("ok", "warn", "bad")
    text = syscheck.text_report(r)
    assert r.device in text


def test_preinst_warns_on_small_pi(tmp_path):
    (tmp_path / "model").write_bytes(b"Raspberry Pi 3 Model B Rev 1.2\0")
    (tmp_path / "meminfo").write_text("MemTotal:         944000 kB\n")
    script = (ROOT / "packaging/linux/preinst").read_text()
    script = script.replace("/proc/device-tree/model", str(tmp_path / "model")).replace(
        "/proc/meminfo", str(tmp_path / "meminfo"))
    res = subprocess.run(["sh", "-c", script, "preinst", "install"], capture_output=True, text=True)
    assert res.returncode == 0                       # warns, never blocks
    assert "too light" in res.stderr and "921 MB" in res.stderr


def pump(app, cond, timeout=120):
    t = time.time()
    while not cond() and time.time() - t < timeout:
        app.processEvents()
        time.sleep(0.02)
    return cond()


def test_project_roundtrip(qapp, demo_file, tmp_path):
    from viautu.app import MainWindow
    w = MainWindow()
    w.open_file(demo_file)
    assert pump(qapp, lambda: w.analysis is not None)
    w.settings.eq_bands[2].gain = 7.5
    w._set_cuts([(1.0, 2.5)])
    w.project = {"path": str(tmp_path / "demo.viautu"), "name": "Demo", "recordings": []}
    w._write_project()
    data = json.loads((tmp_path / "demo.viautu").read_text())
    assert data["format"] == "viautu-project" and data["cuts"] == [[1.0, 2.5]]
    assert w.windowTitle().startswith("Demo")
    w.close()

    w2 = MainWindow()
    w2.open_file(str(tmp_path / "demo.viautu"))
    assert pump(qapp, lambda: w2.analysis is not None and w2.pending_project is None)
    assert w2.cuts == [(1.0, 2.5)]
    assert w2.settings.eq_bands[2].gain == 7.5
    assert not w2.project_dirty
    w2.close()


def test_light_mode_switches_off_ai(qapp):
    from viautu.app import MainWindow
    w = MainWindow()
    w.set_light_mode(True)
    assert w.light_mode and not w.btn_ai.isEnabled()
    w.set_light_mode(False)
    w.close()


def test_record_page_builds(qapp):
    from viautu.app import MainWindow
    w = MainWindow()
    w.set_stage_page(2)
    assert w.stage_stack.currentIndex() == 2 and w.cmb_input.count() >= 1
    w.set_stage_page(0)
    w.close()
