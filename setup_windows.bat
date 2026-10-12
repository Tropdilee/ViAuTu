@echo off
rem Sets up ViAuTu Studio from source on Windows: FFmpeg via winget, a virtual environment (.venv)
rem and the Python packages. Prefer the Setup.exe from the releases page if you just want to use the app.
setlocal

echo === Setting up ViAuTu Studio - Windows ===
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python was not found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/
    pause
    exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo FFmpeg is missing. Trying to install it with winget...
    where winget >nul 2>&1
    if errorlevel 1 (
        echo winget is not available.
        echo Install FFmpeg manually with one of these commands:
        echo   winget install --id Gyan.FFmpeg -e
        echo   choco install ffmpeg -y
        echo Or download FFmpeg from: https://www.gyan.dev/ffmpeg/builds/
        pause
        exit /b 1
    )

    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo Installing FFmpeg with winget failed.
        pause
        exit /b 1
    )

    echo.
    echo FFmpeg has been installed. Close this window, open a NEW terminal window,
    echo and run setup_windows.bat again.
    pause
    exit /b 0
)

where ffprobe >nul 2>&1
if errorlevel 1 (
    echo ffprobe is missing from PATH. Reinstall FFmpeg and open a new terminal.
    pause
    exit /b 1
)

if not exist .venv (
    echo Creating the virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo The virtual environment could not be created.
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo The Python packages could not be installed.
    pause
    exit /b 1
)

echo.
echo === Setup complete ===
echo Start the app with:
echo   .venv\Scripts\activate
echo   python main.py
echo.
pause
