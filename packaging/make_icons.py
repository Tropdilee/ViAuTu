#!/usr/bin/env python3
"""Renders the app icon (the same logo as in the app) to PNG, Windows .ico and macOS .icns.

Usage: python packaging/make_icons.py   ->   packaging/icons/
No extra dependencies: ICO and ICNS both store PNG images, so they are written directly.
"""

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "packaging" / "icons"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from viautu.widgets import paint_logo  # noqa: E402


def render_png(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    pad = size * 0.06                       # small margin, like system icons
    paint_logo(p, QRectF(pad, pad, size - 2 * pad, size - 2 * pad))
    p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def write_ico(path, pngs):
    """ICO with PNG entries (supported since Windows Vista)."""
    sizes = sorted(pngs)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for s in sizes:
        data = pngs[s]
        dim = 0 if s >= 256 else s          # 0 means 256 in the ICO format
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    path.write_bytes(header + entries + blobs)


def write_icns(path, pngs):
    """ICNS with PNG entries: ic07=128, ic08=256, ic09=512, ic10=1024 (512@2x)."""
    types = {128: b"ic07", 256: b"ic08", 512: b"ic09", 1024: b"ic10"}
    body = b"".join(types[s] + struct.pack(">I", 8 + len(pngs[s])) + pngs[s] for s in sorted(types))
    path.write_bytes(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def main():
    QGuiApplication.instance() or QGuiApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    pngs = {s: render_png(s) for s in (16, 24, 32, 48, 64, 128, 256, 512, 1024)}
    for s in (16, 32, 48, 64, 128, 256, 512):
        (OUT / f"viautu-studio-{s}.png").write_bytes(pngs[s])
    (OUT / "viautu-studio.png").write_bytes(pngs[512])
    write_ico(OUT / "viautu-studio.ico", {s: pngs[s] for s in (16, 24, 32, 48, 64, 128, 256)})
    write_icns(OUT / "viautu-studio.icns", pngs)
    print(f"Icons written to {OUT}")


if __name__ == "__main__":
    main()
