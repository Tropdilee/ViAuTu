#!/usr/bin/env python3
"""Builds a self-contained macOS .dmg of ViAuTu Studio on Linux, without a Mac.

Unlike packaging/build.py (PyInstaller, must run on a Mac), this assembles the app from parts that are
already built for macOS:
  - a relocatable Python 3.13 (astral-sh/python-build-standalone),
  - the ready-made macOS packages (wheels) of every library, installed with pip --platform,
  - a static macOS FFmpeg (ffmpeg.martin-riedl.de),
  - ViAuTu's own source code.
The result is an ISO 9660 + Rock Ridge disk image, which macOS opens like any .dmg.

Python 3.13 is bundled on purpose: onnxruntime has no Intel-Mac package for Python 3.14, and its last
Intel release (1.23.2) needs macOS 13.4 or newer.

Usage: python packaging/macos_dmg_from_linux.py [--arch x86_64|arm64]
Output: dist/ViAuTu-Studio-<version>-macOS-<Intel|AppleSilicon>.dmg
Needs: xorriso, internet access. The friend's Mac needs nothing installed.
"""

import argparse
import json
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))

import fetch_ffmpeg  # noqa: E402
from viautu import __version__ as VERSION  # noqa: E402

BUILD = ROOT / "packaging" / "build" / "macos-from-linux"
DIST = ROOT / "dist"
PBS_API = "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest"
PY = "3.13"
APP_NAME = "ViAuTu Studio"

ARCHES = {
    # pip platform tag (newest macOS the wheels may require), minimum macOS, label, extra pins
    "x86_64": {"platform": "macosx_13_0_x86_64", "min_macos": "13.4", "label": "Intel",
               "pins": ["onnxruntime==1.23.2"], "pbs": "x86_64-apple-darwin", "ffmpeg": "amd64"},
    "arm64": {"platform": "macosx_14_0_arm64", "min_macos": "14.4", "label": "AppleSilicon",
              "pins": [], "pbs": "aarch64-apple-darwin", "ffmpeg": "arm64"},
}


def run(cmd, **kw):
    cmd = [str(c) for c in cmd]
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def download(url, dest):
    if dest.exists():
        return dest
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "viautu-build"})
    with urllib.request.urlopen(req, timeout=600) as r:
        dest.write_bytes(r.read())
    return dest


def fetch_python(arch, cache):
    release = json.loads(urllib.request.urlopen(
        urllib.request.Request(PBS_API, headers={"User-Agent": "viautu-build"}), timeout=60).read())
    pattern = re.compile(rf"^cpython-{re.escape(PY)}\.\d+\+\d+-{ARCHES[arch]['pbs']}-install_only_stripped\.tar\.gz$")
    asset = next((a for a in release["assets"] if pattern.match(a["name"])), None)
    if not asset:
        raise SystemExit(f"No Python {PY} build found for {arch}")
    print(f"Python: {asset['name']}")
    return download(asset["browser_download_url"], cache / asset["name"])


def build(arch):
    cfg = ARCHES[arch]
    cache = BUILD / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    stage = BUILD / f"stage-{arch}"
    shutil.rmtree(stage, ignore_errors=True)
    app = stage / f"{APP_NAME}.app"
    contents = app / "Contents"
    res = contents / "Resources"
    (contents / "MacOS").mkdir(parents=True)
    res.mkdir()

    # 1. Relocatable Python
    with tarfile.open(fetch_python(arch, cache)) as t:
        t.extractall(res, filter="tar")          # creates Resources/python
    site = res / "python" / "lib" / f"python{PY}" / "site-packages"

    # 2. Every library as a ready-made macOS package: nothing is compiled on the friend's Mac
    reqs = cache / f"requirements-{arch}.txt"
    reqs.write_text("\n".join((ROOT / "requirements.txt").read_text().splitlines() + cfg["pins"]) + "\n")
    run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
         "--target", site, "--platform", cfg["platform"], "--python-version", PY,
         "--implementation", "cp", "--only-binary=:all:", "--no-compile", "-r", reqs])

    # 3. The app itself, with a macOS FFmpeg next to it (engine.use_bundled_ffmpeg finds <app>/ffmpeg)
    src = res / "app"
    shutil.copytree(ROOT / "viautu", src / "viautu", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for f in ("main.py", "README.md", "README.nl.md", "LICENSE"):
        shutil.copy(ROOT / f, src / f)
    ff = src / "ffmpeg"
    ff.mkdir()
    for tool in ("ffmpeg", "ffprobe"):
        url = fetch_ffmpeg.RIEDL.format(arch=cfg["ffmpeg"], tool=tool)
        print(f"FFmpeg: {url}")
        fetch_ffmpeg._extract_members(fetch_ffmpeg._get(url), "zip", {tool}, ff)
        (ff / tool).chmod(0o755)
    (ff / "SOURCE.txt").write_text("FFmpeg is GPL software. Source: https://ffmpeg.org/download.html\n")

    # 4. Bundle metadata, icon and the launcher
    shutil.copy(ROOT / "packaging" / "icons" / "viautu-studio.icns", res / "AppIcon.icns")
    with open(contents / "Info.plist", "wb") as fh:
        plistlib.dump({
            "CFBundleName": APP_NAME, "CFBundleDisplayName": APP_NAME,
            "CFBundleIdentifier": "io.github.tropdilee.viautu-studio",
            "CFBundleExecutable": "ViAuTuStudio", "CFBundleIconFile": "AppIcon",
            "CFBundlePackageType": "APPL", "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": cfg["min_macos"], "NSHighResolutionCapable": True,
            "LSArchitecturePriority": [arch],
            "CFBundleDocumentTypes": [{"CFBundleTypeName": "Video", "CFBundleTypeRole": "Editor",
                                       "LSHandlerRank": "Alternate",
                                       "LSItemContentTypes": ["public.movie", "public.audio"]}],
        }, fh)
    launcher = contents / "MacOS" / "ViAuTuStudio"
    launcher.write_text(f"""#!/bin/bash
# Starts ViAuTu Studio with the Python, libraries and FFmpeg inside this app.
CONTENTS="$(cd "$(dirname "$0")/.." && pwd)"
RES="$CONTENTS/Resources"
LOG="$HOME/Library/Logs/ViAuTu Studio.log"

need="{cfg['min_macos']}"
have="$(sw_vers -productVersion)"
if [ "$(printf '%s\\n%s\\n' "$need" "$have" | sort -V | head -n1)" != "$need" ]; then
  osascript -e "display alert \\"ViAuTu Studio needs macOS $need or newer\\" message \\"This Mac runs macOS $have.\\""
  exit 1
fi

export PATH="$RES/app/ffmpeg:$PATH"
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME"
# -s -E: ignore any Python the user installed; the app uses only its own copy
exec "$RES/python/bin/python3" -s -E "$RES/app/main.py" "$@" >>"$LOG" 2>&1
""")
    launcher.chmod(0o755)

    # 5. Read-me and the disk image (ISO 9660 + Rock Ridge keeps permissions and the Applications link)
    (stage / "READ ME FIRST.txt").write_text(f"""ViAuTu Studio {VERSION} for macOS ({cfg['label']}, macOS {cfg['min_macos']} or newer)

1. Drag "ViAuTu Studio" onto the Applications folder in this window.
2. Open it from Applications. macOS blocks it the first time, because the app is not
   signed with a paid Apple developer account:
     click Done, open System Settings -> Privacy & Security, scroll down and click
     "Open Anyway", then confirm with Open.
3. After that it opens normally. Everything it needs is inside the app: you do not
   need to install Python or FFmpeg.

Using it: click Open (or drop a video on the window). The analysis chooses the
settings; press Space to listen, A = original, B = enhanced. Export saves
"<name>_verbeterd.mp4" next to the original.

Language: View -> Taal / Language (Dutch or English).
Problems? The log is in ~/Library/Logs/ViAuTu Studio.log
""")
    (stage / "Applications").symlink_to("/Applications")
    DIST.mkdir(exist_ok=True)
    out = DIST / f"ViAuTu-Studio-{VERSION}-macOS-{cfg['label']}.dmg"
    out.unlink(missing_ok=True)
    run(["xorriso", "-as", "mkisofs", "-quiet", "-V", APP_NAME, "-R", "-iso-level", "3",
         "-o", out, stage])
    print(f"\n{out}  ({out.stat().st_size / 1e6:.0f} MB)")
    return out, stage


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arch", choices=sorted(ARCHES), default="x86_64")
    build(ap.parse_args().arch)
