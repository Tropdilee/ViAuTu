#!/usr/bin/env bash
# Sets up ViAuTu Studio from source on Linux: system packages, a virtual environment (.venv) and the
# Python packages. Prefer the .deb or AppImage from the releases page if you just want to use the app.
set -e

echo "=== Setting up ViAuTu Studio - Linux ==="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is missing. Install Python 3.10 or newer."
  exit 1
fi

if [ -f /etc/os-release ]; then
  . /etc/os-release
fi

# Kali, Mint, Pop!_OS etc. have their own ID but ID_LIKE=debian/ubuntu/arch
DISTRO=" ${ID:-} ${ID_LIKE:-} "

need_ffmpeg=0
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  need_ffmpeg=1
fi
need_venv=0
if ! python3 -m venv --help >/dev/null 2>&1 || ! python3 -c "import ensurepip" >/dev/null 2>&1; then
  need_venv=1
fi
# Qt 6.5+ needs libxcb-cursor for its window ("could not load the Qt platform plugin xcb")
need_qt=0
if command -v ldconfig >/dev/null 2>&1 && ! ldconfig -p 2>/dev/null | grep -q "libxcb-cursor.so.0"; then
  need_qt=1
fi

if [ "$need_ffmpeg" = 1 ] || [ "$need_venv" = 1 ] || [ "$need_qt" = 1 ]; then
  echo "FFmpeg, Python venv and/or Qt libraries are missing; installing..."

  case "$DISTRO" in
    *" debian "*|*" ubuntu "*)
      sudo apt update
      sudo apt install -y ffmpeg python3-venv python3-pip libxcb-cursor0
      ;;
    *" fedora "*)
      sudo dnf install -y ffmpeg python3-pip xcb-util-cursor
      ;;
    *" arch "*)
      sudo pacman -Sy --noconfirm ffmpeg python-pip xcb-util-cursor
      ;;
    *)
      echo "Unknown distribution (${ID:-unknown}). Install FFmpeg and Python venv manually."
      exit 1
      ;;
  esac
fi

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo
echo "=== Setup complete ==="
echo "Start the app with:"
echo "  source .venv/bin/activate"
echo "  python main.py"
