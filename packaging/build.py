#!/usr/bin/env python3
"""Builds the ViAuTu Studio installers for the platform it runs on.

  Linux:   dist/viautu-studio_<version>_<amd64|arm64>.deb (Debian, Ubuntu, Kali, Raspberry Pi OS; system FFmpeg)
           dist/ViAuTu-Studio-<version>-<x86_64|aarch64>.AppImage (any distribution; FFmpeg included)
  Windows: dist/ViAuTu-Studio-<version>-Windows-x64-Setup.exe or -arm64-Setup.exe (Inno Setup 6; FFmpeg included)
  macOS:   dist/ViAuTu-Studio-<version>-macOS-<arch>.dmg       (FFmpeg included)

Every build is checked with the app's own self-test (`--selftest`) before it is packaged.

Usage:
  pip install -r requirements.txt -r requirements-build.txt
  python packaging/build.py                 # everything for this platform
  python packaging/build.py --only deb      # Linux: just the .deb (or: appimage)
"""

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))

import fetch_ffmpeg  # noqa: E402
from viautu import __version__ as VERSION  # noqa: E402

BUILD = ROOT / "packaging" / "build"
DIST = ROOT / "dist"
PYI_DIST = DIST / "pyinstaller"
ICONS = ROOT / "packaging" / "icons"
ARM = platform.machine().lower() in ("aarch64", "arm64")
DEB_ARCH = "arm64" if ARM else "amd64"
APPIMAGE_ARCH = "aarch64" if ARM else "x86_64"
APPIMAGETOOL = f"https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-{APPIMAGE_ARCH}.AppImage"
ICON_SIZES = (16, 32, 48, 64, 128, 256, 512)


def run(cmd, **kw):
    cmd = [str(c) for c in cmd]
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def clean(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def ensure_icons():
    if not (ICONS / "viautu-studio.ico").exists():
        run([sys.executable, ROOT / "packaging" / "make_icons.py"])


def pyinstaller(ffmpeg_dir=None):
    env = dict(os.environ)
    env.pop("VIAUTU_FFMPEG_DIR", None)
    if ffmpeg_dir:
        env["VIAUTU_FFMPEG_DIR"] = str(ffmpeg_dir)
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", PYI_DIST, "--workpath", BUILD / "pyinstaller", ROOT / "packaging" / "viautu.spec"], env=env)


def selftest(executable, extra_env=None):
    """Runs the packaged app headless and fails the build if any check fails."""
    report = BUILD / "selftest.json"
    clean(report)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", **(extra_env or {}))
    res = subprocess.run([str(executable), "--selftest", str(report)], env=env, timeout=900,
                         stdout=subprocess.DEVNULL)
    if report.exists():
        print(report.read_text(encoding="utf-8"))
    if res.returncode != 0:
        raise SystemExit(f"Self-test failed for {executable} (exit code {res.returncode})")
    print(f"Self-test passed: {executable}")


def install_tree(src, dst):
    shutil.copytree(src, dst, symlinks=True)
    for p in [dst, *dst.rglob("*")]:            # predictable permissions in the package
        if p.is_symlink():
            continue
        mode = p.stat().st_mode
        if p.is_dir() or mode & stat.S_IXUSR:
            p.chmod(0o755)
        else:
            p.chmod(0o644)


# ---------------------------------------------------------------- Linux

def build_deb(app_dir):
    root = BUILD / "deb" / f"viautu-studio_{VERSION}_{DEB_ARCH}"
    clean(root)
    install_tree(app_dir, root / "opt" / "viautu-studio")
    (root / "usr" / "bin").mkdir(parents=True)
    os.symlink("../../opt/viautu-studio/viautu-studio", root / "usr" / "bin" / "viautu-studio")
    apps = root / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    shutil.copy(ROOT / "packaging" / "linux" / "viautu-studio.desktop", apps)
    for s in ICON_SIZES:
        d = root / "usr" / "share" / "icons" / "hicolor" / f"{s}x{s}" / "apps"
        d.mkdir(parents=True)
        shutil.copy(ICONS / f"viautu-studio-{s}.png", d / "viautu-studio.png")
    doc = root / "usr" / "share" / "doc" / "viautu-studio"
    doc.mkdir(parents=True)
    (doc / "copyright").write_text(
        "ViAuTu Studio\nLicense: GPL-3.0-or-later\n"
        "On Debian systems the full license is in /usr/share/common-licenses/GPL-3.\n"
        "Bundled model files and their licenses: /opt/viautu-studio/_internal/viautu/models/README.md\n",
        encoding="utf-8")
    for p in [root, *root.rglob("*")]:             # 755 directories everywhere (dpkg/lintian convention)
        if p.is_dir() and not p.is_symlink():
            p.chmod(0o755)
    for p in (root / "usr" / "share").rglob("*"):
        if p.is_file() and not p.is_symlink():
            p.chmod(0o644)

    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()) // 1024
    debian = root / "DEBIAN"
    debian.mkdir()
    (debian / "control").write_text(f"""Package: viautu-studio
Version: {VERSION}
Section: video
Priority: optional
Architecture: {DEB_ARCH}
Depends: ffmpeg (>= 7:6.1), libegl1, libxkbcommon-x11-0, libxcb-cursor0, libfontconfig1, libdbus-1-3
Installed-Size: {size_kb}
Maintainer: Tropdilee <131278135+Tropdilee@users.noreply.github.com>
Homepage: https://github.com/Tropdilee
Description: Make speech in videos intelligible
 ViAuTu Studio analyses the audio of a video, finds out why voices are hard
 to understand and rebuilds the soundtrack: loudness, clarity EQ, noise
 reduction, levelling and two-pass loudness normalisation. Includes AI tuning
 (DNSMOS), batch processing and Whisper transcription. Dutch and English.
""", encoding="utf-8")
    shutil.copy(ROOT / "packaging" / "linux" / "preinst", debian / "preinst")   # system check before installing
    (debian / "preinst").chmod(0o755)
    debian.chmod(0o755)
    (debian / "control").chmod(0o644)
    out = DIST / f"viautu-studio_{VERSION}_{DEB_ARCH}.deb"
    clean(out)
    run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, out])
    return out


def build_appimage(app_dir):
    ffmpeg = fetch_ffmpeg.fetch(BUILD / "ffmpeg")
    appdir = BUILD / "AppDir"
    clean(appdir)
    lib = appdir / "usr" / "lib" / "viautu-studio"
    install_tree(app_dir, lib)
    target = lib / "_internal" / "ffmpeg"
    target.mkdir()
    for f in ffmpeg.iterdir():
        shutil.copy2(f, target / f.name)
    (appdir / "AppRun").write_text(
        '#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
        'exec "$HERE/usr/lib/viautu-studio/viautu-studio" "$@"\n', encoding="utf-8")
    (appdir / "AppRun").chmod(0o755)
    shutil.copy(ROOT / "packaging" / "linux" / "viautu-studio.desktop", appdir)
    shutil.copy(ICONS / "viautu-studio-256.png", appdir / "viautu-studio.png")
    icondir = appdir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icondir.mkdir(parents=True)
    shutil.copy(ICONS / "viautu-studio-256.png", icondir / "viautu-studio.png")

    tool = BUILD / "tools" / f"appimagetool-{APPIMAGE_ARCH}.AppImage"
    if not tool.exists():
        tool.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {APPIMAGETOOL}")
        req = urllib.request.Request(APPIMAGETOOL, headers={"User-Agent": "viautu-build"})
        with urllib.request.urlopen(req, timeout=300) as r:
            tool.write_bytes(r.read())
        tool.chmod(0o755)
    out = DIST / f"ViAuTu-Studio-{VERSION}-{APPIMAGE_ARCH}.AppImage"
    clean(out)
    env = dict(os.environ, ARCH=APPIMAGE_ARCH, APPIMAGE_EXTRACT_AND_RUN="1")   # works without FUSE (CI, containers)
    run([tool, "--no-appstream", appdir, out], env=env)
    selftest(out, {"APPIMAGE_EXTRACT_AND_RUN": "1"})
    return out


def build_linux(only):
    pyinstaller()
    app_dir = PYI_DIST / "viautu-studio"
    selftest(app_dir / "viautu-studio")
    outputs = []
    if only in (None, "deb"):
        outputs.append(build_deb(app_dir))
    if only in (None, "appimage"):
        outputs.append(build_appimage(app_dir))
    return outputs


# ---------------------------------------------------------------- Windows

def find_iscc():
    for candidate in (shutil.which("iscc"), shutil.which("ISCC"),
                      r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe"):
        if candidate and Path(candidate).exists():
            return candidate
    raise SystemExit("Inno Setup 6 not found. Install it from https://jrsoftware.org/isdl.php "
                     "(or: choco install innosetup).")


def build_windows():
    ffmpeg = fetch_ffmpeg.fetch(BUILD / "ffmpeg")
    pyinstaller(ffmpeg)
    app_dir = PYI_DIST / "ViAuTu Studio"
    selftest(app_dir / "ViAuTu Studio.exe")
    arch = "arm64" if ARM else "x64"          # native Windows on ARM needs an ARM64 Python
    run([find_iscc(), f"/DAppVersion={VERSION}", f"/DArch={arch}", f"/DSourceDir={app_dir}", f"/DOutputDir={DIST}",
         ROOT / "packaging" / "windows" / "viautu.iss"])
    return [DIST / f"ViAuTu-Studio-{VERSION}-Windows-{arch}-Setup.exe"]


# ---------------------------------------------------------------- macOS

def build_macos():
    ffmpeg = fetch_ffmpeg.fetch(BUILD / "ffmpeg")
    pyinstaller(ffmpeg)
    app = PYI_DIST / "ViAuTu Studio.app"
    # Ad-hoc signature over the whole bundle (required to run on Apple Silicon). Without a paid Apple
    # Developer ID the app is not notarised: users open it the first time via right-click -> Open.
    run(["codesign", "--force", "--deep", "--sign", "-", app])
    selftest(app / "Contents" / "MacOS" / "ViAuTu Studio")
    staging = BUILD / "dmg"
    clean(staging)
    staging.mkdir(parents=True)
    shutil.copytree(app, staging / app.name, symlinks=True)
    os.symlink("/Applications", staging / "Applications")
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    out = DIST / f"ViAuTu-Studio-{VERSION}-macOS-{arch}.dmg"
    clean(out)
    make_dmg(staging, out)
    return [out]


def make_dmg(staging, out, attempts=5):
    """hdiutil create, retried: on CI Macs it sometimes fails with "Resource busy" (a background service
    still holds the files) or hangs, while the next attempt works."""
    cmd = ["hdiutil", "create", "-volname", "ViAuTu Studio", "-srcfolder", str(staging), "-ov", "-format", "UDZO",
           str(out)]
    for attempt in range(1, attempts + 1):
        print("+", " ".join(cmd), f"(attempt {attempt})", flush=True)
        try:
            if subprocess.run(cmd, timeout=600).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            print("hdiutil took longer than 10 minutes", flush=True)
        if attempt < attempts:
            subprocess.run(["sync"])
            time.sleep(15 * attempt)
    raise SystemExit(f"hdiutil create failed {attempts} times")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=["deb", "appimage"], help="Linux: build only this format")
    parser.add_argument("--dev", action="store_true",
                        help="test build between releases: version <version>+git<count>.<commit>, so its file name and "
                             "package version differ from the released installer (and it upgrades it)")
    args = parser.parse_args()
    if args.dev:
        global VERSION
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True).stdout.strip() or "local"
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        # The commit count goes first: hashes are random, and package managers compare versions in order
        count = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, capture_output=True,
                               text=True).stdout.strip() or "0"
        VERSION = f"{VERSION}+git{count}.{commit}" + (".dirty" if dirty else "")   # .dirty = uncommitted changes
    BUILD.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    ensure_icons()
    system = platform.system()
    if system == "Linux":
        outputs = build_linux(args.only)
    elif system == "Windows":
        outputs = build_windows()
    elif system == "Darwin":
        outputs = build_macos()
    else:
        raise SystemExit(f"Unsupported platform: {system}")
    print("\nInstallers:")
    for o in outputs:
        print(f"  {o}  ({o.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
