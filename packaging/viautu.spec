# PyInstaller spec for ViAuTu Studio. Run via packaging/build.py (which also builds the installers).
# Output: dist/pyinstaller/<app>/ (one folder), or dist/pyinstaller/ViAuTu Studio.app on macOS.
# -*- mode: python -*-

import os
import platform
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821  (SPECPATH is provided by PyInstaller)
sys.path.insert(0, str(ROOT))
from viautu import __version__  # noqa: E402

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
ICONS = ROOT / "packaging" / "icons"
NAME = "viautu-studio" if sys.platform.startswith("linux") else "ViAuTu Studio"

datas = [
    (str(ROOT / "viautu" / "models"), "viautu/models"),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "README.nl.md"), "."),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "RELEASE_NOTES.md"), "."),
]
datas += collect_data_files("faster_whisper")          # Silero VAD model
binaries = collect_dynamic_libs("ctranslate2")          # Whisper inference engine

# Static FFmpeg for Windows/macOS (build.py downloads it). Linux .deb uses the distribution's FFmpeg;
# the AppImage gets it copied in afterwards.
ffmpeg_dir = os.environ.get("VIAUTU_FFMPEG_DIR")
if ffmpeg_dir and Path(ffmpeg_dir).is_dir():
    for f in Path(ffmpeg_dir).iterdir():
        if f.is_file():
            (binaries if f.suffix in ("", ".exe") else datas).append((str(f), "ffmpeg"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["PyQt6.QtMultimedia", "PyQt6.QtMultimediaWidgets", "viautu.selftest"],   # imported lazily
    excludes=["tkinter", "matplotlib", "pandas", "scipy", "IPython", "pytest",
              "PyQt6.QtWebEngineCore", "PyQt6.QtWebEngineWidgets", "PyQt6.QtQml", "PyQt6.QtQuick",
              "PyQt6.Qt3DCore", "PyQt6.QtBluetooth", "PyQt6.QtSql", "PyQt6.QtTest", "PyQt6.QtDesigner"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    icon=str(ICONS / ("viautu-studio.ico" if IS_WIN else "viautu-studio.icns")) if (IS_WIN or IS_MAC) else None,
    target_arch=None,
)

coll = COLLECT(exe, a.binaries, a.datas, name=NAME)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="ViAuTu Studio.app",
        icon=str(ICONS / "viautu-studio.icns"),
        bundle_identifier="io.github.tropdilee.viautu-studio",
        version=__version__,
        info_plist={
            "CFBundleName": "ViAuTu Studio",
            "CFBundleDisplayName": "ViAuTu Studio",
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "14.4" if platform.machine() == "arm64" else "13.4",
            "NSHumanReadableCopyright": "GPL-3.0-or-later",
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Video",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.movie", "public.audio"],
            }],
        },
    )
