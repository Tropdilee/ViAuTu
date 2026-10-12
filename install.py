#!/usr/bin/env python3
"""Install helper for running ViAuTu Studio from source: Python packages and FFmpeg.

Usage: python install.py
(Prefer the ready-made installers from the GitHub releases page if you just want to use the app.)
"""

import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIREMENTS = ROOT / "requirements.txt"


def run(command, label):
    print(f"\n> {label}")
    try:
        subprocess.run(command, check=True)
        return True
    except FileNotFoundError:
        print(f"Command not found: {command[0]}")
    except subprocess.CalledProcessError as error:
        print(f"Command failed with exit code {error.returncode}.")
    return False


def has_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


def install_python_packages():
    return run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], "Updating pip") and run(
        [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS)],
        "Installing Python packages"
    )


def install_linux_ffmpeg():
    os_release = ""
    try:
        os_release = Path("/etc/os-release").read_text(encoding="utf-8").lower()
    except OSError:
        pass

    # Kali, Mint, Pop!_OS etc. report ID_LIKE=debian/ubuntu
    if "debian" in os_release or "ubuntu" in os_release:
        return run(["sudo", "apt", "update"], "Updating APT package lists") and run(
            ["sudo", "apt", "install", "-y", "ffmpeg", "libxcb-cursor0"], "Installing FFmpeg via APT"
        )
    if "fedora" in os_release:
        return run(["sudo", "dnf", "install", "-y", "ffmpeg", "xcb-util-cursor"], "Installing FFmpeg via DNF")
    if "arch" in os_release or Path("/etc/arch-release").exists():
        return run(["sudo", "pacman", "-Sy", "--noconfirm", "ffmpeg", "xcb-util-cursor"],
                   "Installing FFmpeg via pacman")

    print("Unknown Linux distribution. Install FFmpeg with your package manager.")
    return False


def install_windows_ffmpeg():
    if shutil.which("winget"):
        ok = run(
            ["winget", "install", "--id", "Gyan.FFmpeg", "-e", "--accept-source-agreements",
             "--accept-package-agreements"],
            "Installing FFmpeg via winget"
        )
        if ok:
            print("\nOpen a new terminal window and run python install.py again.")
        return ok

    print("winget was not found.")
    print("Install FFmpeg manually with one of these options:")
    print("  winget install --id Gyan.FFmpeg -e")
    print("  choco install ffmpeg -y")
    print("  Or download: https://www.gyan.dev/ffmpeg/builds/")
    return False


def main():
    print("=== Installing ViAuTu Studio ===")
    print(f"Platform: {platform.system()} {platform.release()}")
    print(f"Python: {sys.version.split()[0]}")

    if not install_python_packages():
        print("\nThe Python packages could not be installed.")
        return 1

    if has_ffmpeg():
        print("\nFFmpeg and ffprobe were found.")
        print("All set. Start with: python main.py")
        return 0

    print("\nFFmpeg and/or ffprobe were not found in PATH.")
    if platform.system() == "Windows":
        install_windows_ffmpeg()
    elif platform.system() == "Linux":
        install_linux_ffmpeg()
    elif platform.system() == "Darwin" and shutil.which("brew"):
        run(["brew", "install", "ffmpeg"], "Installing FFmpeg via Homebrew")
    else:
        print("Automatic FFmpeg installation is only set up for Windows, Linux and macOS (Homebrew).")

    print("\nCheck afterwards with: ffmpeg -version")
    print("You may need to open a new terminal window after installing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
