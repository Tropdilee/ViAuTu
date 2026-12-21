#!/usr/bin/env python3
"""Makes the README screenshots in docs/ from the synthetic demo recording (no private material).

Usage:  python tools/screenshots.py            (English and Dutch)
        python tools/screenshots.py en
Runs without a display (Qt offscreen) and with temporary settings, so your own settings are not touched.
"""

import math
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="viautu_shots_cfg_")
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="viautu_shots_data_")

import subprocess  # noqa: E402

from PyQt6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
from PyQt6.QtMultimediaWidgets import QVideoWidget  # noqa: E402
from PyQt6.QtWidgets import QApplication, QTabWidget  # noqa: E402

from tools.make_demo import make_demo  # noqa: E402
from viautu import app as A, i18n, theme as T  # noqa: E402

DOCS = ROOT / "docs"
SIZE = (1600, 1100)


def pump(qa, seconds=0.0, until=None, timeout=180):
    end = time.time() + (timeout if until else seconds)
    while time.time() < end:
        qa.processEvents()
        if until and until():
            return True
        time.sleep(0.02)
    return until is None


def idle(w):
    workers = [w.preview_worker, w.thumb_worker] + list(getattr(w, "workers", []))
    return w.analysis is not None and not any(x is not None and x.isRunning() for x in workers)


def shoot(qa, lang, demo):
    i18n.set_language(lang)
    w = A.MainWindow()
    w.resize(*SIZE)
    w.show()
    w.open_file(demo)
    pump(qa, until=lambda: idle(w))
    pump(qa, 1.5)
    w.grab().save(str(DOCS / f"screenshot_{lang}.png"))

    w.tabs.setCurrentIndex(A.TAB_CHAIN)
    pump(qa, 0.5)
    w.grab().save(str(DOCS / f"screenshot_chain_{lang}.png"))
    w.tabs.setCurrentIndex(A.TAB_DIAGNOSE)

    w.set_stage_page(1)                             # video editing, with one cut
    pump(qa, until=lambda: idle(w))
    w._set_cuts([(5.2, 7.4)])
    pump(qa, 1.0)
    shot = w.grab()
    # Without a display the video widget stays black: paint a frame of the demo where it is
    video = w.findChild(QVideoWidget)
    frame = Path(tempfile.mkdtemp()) / "frame.png"
    # The demo's picture is one flat colour: show a labelled stand-in picture with its sound wave instead
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "gradients=s=1280x720:c0=0x16324a:c1=0x0f5a55:x0=0:y0=0:x1=1280:y1=720:d=1",
                    "-i", demo, "-filter_complex",
                    "[1:a]volume=32dB,showwavespic=s=1100x260:colors=0x37d6c0[w];[0:v][w]overlay=90:300,"
                    "drawtext=text='demo.mp4':fontcolor=white@0.85:fontsize=54:x=90:y=150",
                    "-frames:v", "1", str(frame)], check=True)
    if video is not None and frame.exists():
        img = QImage(str(frame))
        area = QRect(video.mapTo(w, QPoint(0, 0)), video.size())
        fit = img.scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        p = QPainter(shot)
        p.fillRect(area, Qt.GlobalColor.black)
        p.drawImage(area.x() + (area.width() - fit.width()) // 2, area.y() + (area.height() - fit.height()) // 2, fit)
        p.end()
    shot.save(str(DOCS / f"screenshot_editor_{lang}.png"))

    w.set_stage_page(2)                             # recording, with simulated speech levels
    pump(qa, 0.3)
    w.recorder.stop()
    w.cmb_input.blockSignals(True)
    w.cmb_input.clear()
    w.cmb_input.addItem("USB Microphone  ·  " + i18n.tr("standaard"), None)
    w.cmb_input.blockSignals(False)
    w.btn_record.setEnabled(True)
    for i in range(420):
        syllable = abs(math.sin(i / 3.1)) * (0.4 if (i // 45) % 4 == 3 else 1.0)
        peak = -36 + 30 * syllable
        clip = i == 330
        w._on_levels(-0.1 if clip else min(peak, -1.0), peak - 11, clip)
    w.lbl_rec_time.setText("0:17.4")
    pump(qa, 0.5)
    w.grab().save(str(DOCS / f"screenshot_record_{lang}.png"))

    from viautu.about import AboutDialog
    d = AboutDialog(w)
    d.resize(720, 620)
    d.findChild(QTabWidget).setCurrentIndex(1)
    d.show()
    pump(qa, 0.5)
    d.grab().save(str(DOCS / f"about_features_{lang}.png"))
    d.close()
    w.set_stage_page(0)
    w.close()
    pump(qa, 0.5)


def main():
    langs = sys.argv[1:] or ["en", "nl"]
    qa = QApplication(sys.argv)
    qa.setStyle("Fusion")
    qa.setFont(T.app_font(9.5))
    qa.setStyleSheet(T.STYLESHEET + T.checkmark_css())
    demo = make_demo(Path(tempfile.mkdtemp(prefix="viautu_shots_")) / "demo.mp4")
    for lang in langs:
        shoot(qa, lang, str(demo))
        print("screenshots:", lang)


if __name__ == "__main__":
    main()
