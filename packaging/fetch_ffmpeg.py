#!/usr/bin/env python3
"""Downloads static FFmpeg + ffprobe builds to bundle with the installers.

  Windows x64/ARM64, Linux x86_64/ARM64: BtbN/FFmpeg-Builds, newest release branch, GPL ("latest" release)
  macOS arm64 / x86_64:   ffmpeg.martin-riedl.de, latest release

Usage: python packaging/fetch_ffmpeg.py [target_dir]     (default: packaging/build/ffmpeg)
FFmpeg is GPL software; its source code is available from https://ffmpeg.org.
"""

import io
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TARGET = ROOT / "packaging" / "build" / "ffmpeg"
BTBN_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest"
RIEDL = "https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/{tool}.zip"


def _get(url, attempts=3):
    last = None
    for _ in range(attempts):
        try:
            headers = {"User-Agent": "viautu-build"}
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            if token and url.startswith("https://api.github.com/"):
                headers["Authorization"] = f"Bearer {token}"     # avoids the anonymous rate limit in CI
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:      # flaky mirrors: retry
            last = e
    raise RuntimeError(f"Download failed: {url}: {last}")


def _btbn_asset(platform_tag, suffix):
    """Newest numbered release branch, e.g. ffmpeg-n9.0-latest-win64-gpl-9.0.zip (not 'master', not 'shared')."""
    release = json.loads(_get(BTBN_API))
    pattern = re.compile(rf"^ffmpeg-n(\d+)\.(\d+)-latest-{platform_tag}-gpl-[\d.]+{re.escape(suffix)}$")
    best = None
    for asset in release.get("assets", []):
        m = pattern.match(asset["name"])
        if m:
            key = (int(m.group(1)), int(m.group(2)))
            if best is None or key > best[0]:
                best = (key, asset["browser_download_url"], asset["name"])
    if not best:
        raise RuntimeError(f"No BtbN build found for {platform_tag}")
    return best[1], best[2]


def _extract_members(blob, kind, wanted, target):
    found = {}
    if kind == "zip":
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for name in z.namelist():
                base = name.rsplit("/", 1)[-1]
                if base in wanted:
                    (target / base).write_bytes(z.read(name))
                    found[base] = target / base
    else:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:xz") as t:
            for member in t.getmembers():
                base = member.name.rsplit("/", 1)[-1]
                if member.isfile() and base in wanted:
                    (target / base).write_bytes(t.extractfile(member).read())
                    found[base] = target / base
    missing = set(wanted) - set(found)
    if missing:
        raise RuntimeError(f"Missing in archive: {sorted(missing)}")
    return found


def fetch(target=DEFAULT_TARGET):
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    system, machine = platform.system(), platform.machine().lower()

    if system == "Windows":
        url, name = _btbn_asset("winarm64" if machine in ("arm64", "aarch64") else "win64", ".zip")
        print(f"FFmpeg: {name}")
        files = _extract_members(_get(url), "zip", {"ffmpeg.exe", "ffprobe.exe"}, target)
    elif system == "Linux" and machine in ("x86_64", "amd64", "aarch64", "arm64"):
        url, name = _btbn_asset("linuxarm64" if machine in ("aarch64", "arm64") else "linux64", ".tar.xz")
        print(f"FFmpeg: {name}")
        files = _extract_members(_get(url), "tar", {"ffmpeg", "ffprobe"}, target)
    elif system == "Darwin":
        arch = "arm64" if machine in ("arm64", "aarch64") else "amd64"
        files = {}
        for tool in ("ffmpeg", "ffprobe"):
            url = RIEDL.format(arch=arch, tool=tool)
            print(f"FFmpeg: {url}")
            files.update(_extract_members(_get(url), "zip", {tool}, target))
    else:
        raise RuntimeError(f"No static FFmpeg source configured for {system} {machine}")

    for path in files.values():
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    exe = target / ("ffmpeg.exe" if system == "Windows" else "ffmpeg")
    version = subprocess.run([str(exe), "-version"], capture_output=True, text=True, check=True).stdout
    print(version.splitlines()[0])
    (target / "SOURCE.txt").write_text(
        "These FFmpeg binaries are distributed under the GNU GPL. Source code: https://ffmpeg.org/download.html\n"
        + version.splitlines()[0] + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    print(fetch(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TARGET))
