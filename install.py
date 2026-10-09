#!/usr/bin/env python3
"""Installatiehulp voor ViAuTu Studio: Python-pakketten en FFmpeg.

Gebruik: python install.py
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
        print(f"Commando niet gevonden: {command[0]}")
    except subprocess.CalledProcessError as error:
        print(f"Opdracht mislukt met foutcode {error.returncode}.")
    return False


def has_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


def install_python_packages():
    return run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], "Pip bijwerken") and run(
        [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS)],
        "Python-pakketten installeren"
    )


def install_linux_ffmpeg():
    os_release = ""
    try:
        os_release = Path("/etc/os-release").read_text(encoding="utf-8").lower()
    except OSError:
        pass

    if "debian" in os_release or "ubuntu" in os_release:
        return run(["sudo", "apt", "update"], "APT pakketlijst bijwerken") and run(
            ["sudo", "apt", "install", "-y", "ffmpeg"], "FFmpeg installeren via APT"
        )
    if "fedora" in os_release:
        return run(["sudo", "dnf", "install", "-y", "ffmpeg"], "FFmpeg installeren via DNF")
    if "arch" in os_release or Path("/etc/arch-release").exists():
        return run(["sudo", "pacman", "-Sy", "--noconfirm", "ffmpeg"], "FFmpeg installeren via pacman")

    print("Onbekende Linux-distributie. Installeer FFmpeg handmatig via je pakketbeheerder.")
    return False


def install_windows_ffmpeg():
    if shutil.which("winget"):
        ok = run(
            ["winget", "install", "--id", "Gyan.FFmpeg", "-e", "--accept-source-agreements", "--accept-package-agreements"],
            "FFmpeg installeren via winget"
        )
        if ok:
            print("\nStart een nieuw terminalvenster en voer daarna opnieuw python install.py uit.")
        return ok

    print("winget is niet gevonden.")
    print("Installeer FFmpeg handmatig via een van deze opties:")
    print("  winget install --id Gyan.FFmpeg -e")
    print("  choco install ffmpeg -y")
    print("  Of download: https://www.gyan.dev/ffmpeg/builds/")
    return False


def main():
    print("=== Installatie ViAuTu Studio ===")
    print(f"Platform: {platform.system()} {platform.release()}")
    print(f"Python: {sys.version.split()[0]}")

    if not install_python_packages():
        print("\nPython-pakketten konden niet worden geïnstalleerd.")
        return 1

    if has_ffmpeg():
        print("\nFFmpeg en ffprobe zijn gevonden.")
        print("Alles is gereed. Start met: python main.py")
        return 0

    print("\nFFmpeg en/of ffprobe zijn niet gevonden in PATH.")
    if platform.system() == "Windows":
        install_windows_ffmpeg()
    elif platform.system() == "Linux":
        install_linux_ffmpeg()
    elif platform.system() == "Darwin" and shutil.which("brew"):
        run(["brew", "install", "ffmpeg"], "FFmpeg installeren via Homebrew")
    else:
        print("Automatische FFmpeg-installatie is alleen ingesteld voor Windows, Linux en macOS (Homebrew).")

    print("\nControleer daarna met: ffmpeg -version")
    print("Start na installatie eventueel een nieuw terminalvenster.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
