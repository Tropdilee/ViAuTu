@echo off
setlocal

echo === Setup ViAuTu Studio - Windows ===
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python is niet gevonden.
    echo Installeer Python 3.10 of hoger vanaf https://www.python.org/downloads/
    pause
    exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo FFmpeg ontbreekt. Proberen te installeren met winget...
    where winget >nul 2>&1
    if errorlevel 1 (
        echo winget is niet beschikbaar.
        echo Installeer FFmpeg handmatig met een van deze opdrachten:
        echo   winget install --id Gyan.FFmpeg -e
        echo   choco install ffmpeg -y
        echo Of download FFmpeg via: https://www.gyan.dev/ffmpeg/builds/
        pause
        exit /b 1
    )

    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo Installatie van FFmpeg via winget is mislukt.
        pause
        exit /b 1
    )

    echo.
    echo FFmpeg is geinstalleerd. Sluit dit venster, open een NIEUW terminalvenster,
    echo en voer setup_windows.bat opnieuw uit.
    pause
    exit /b 0
)

where ffprobe >nul 2>&1
if errorlevel 1 (
    echo ffprobe ontbreekt in PATH. Installeer FFmpeg opnieuw en open een nieuwe terminal.
    pause
    exit /b 1
)

if not exist .venv (
    echo Virtuele omgeving maken...
    python -m venv .venv
    if errorlevel 1 (
        echo Virtuele omgeving kon niet worden gemaakt.
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Python-pakketten konden niet worden geinstalleerd.
    pause
    exit /b 1
)

echo.
echo === Installatie voltooid ===
echo Start de app met:
echo   .venv\Scripts\activate
echo   python main.py
echo.
pause
