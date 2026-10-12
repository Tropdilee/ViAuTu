#!/usr/bin/env bash
# Sets up ViAuTu Studio from source on macOS: FFmpeg via Homebrew, a virtual environment (.venv) and
# the Python packages. Prefer the .dmg from the releases page if you just want to use the app.
set -e

echo "=== Setting up ViAuTu Studio - macOS ==="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is missing. Install Python 3.10 or newer from https://www.python.org/downloads/"
  echo "or with Homebrew: brew install python"
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python $(python3 -V 2>&1) is too old; ViAuTu Studio needs Python 3.10 or newer."
  echo "Install a newer one with: brew install python"
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "FFmpeg is missing and Homebrew was not found."
    echo "Install Homebrew from https://brew.sh and run this script again,"
    echo "or install FFmpeg yourself so that 'ffmpeg' and 'ffprobe' are in PATH."
    exit 1
  fi
  echo "Installing FFmpeg via Homebrew..."
  brew install ffmpeg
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
