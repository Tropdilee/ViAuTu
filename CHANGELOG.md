# Changelog

## 3.0.0: ViAuTu Studio

- New interface: dark studio theme, waveform overview with speech detection, interactive spectrum/EQ graph,
  gapless A/B preview with level matching, before/after meters.
- Automatic analysis and recommendations (loudness, speech detection, SNR, bandwidth, pitch, hum, clipping,
  bangs, level spread, tonal balance against the ANSI S3.5 speech spectrum).
- AI tuning with DNSMOS P.835.
- Expanded audio chain: declipper, declicker, hum notches, neural noise reduction (RNNoise), expander,
  4-band EQ, peak limiter, compressor, leveler, de-esser, exciter, two-pass EBU R128 normalisation.
- Audio is processed at 48 kHz with the original channels (previously 16 kHz mono).
- Batch processing with per-file analysis.
- Transcription now also writes SRT subtitles, with a language choice that includes automatic detection.
- Menu bar with the most-used settings, user presets, recent files.
- Dutch and English interface, switchable live.
- Installers: Windows Setup.exe (Inno Setup), macOS .dmg, Linux .deb and AppImage, with FFmpeg bundled
  (except in the .deb). Built on GitHub Actions; every build passes the built-in `--selftest` first.
- No console windows on Windows; error output goes to a log file in installed builds; macOS "Open With".
- `setup_macos.sh`; all code comments, docstrings and install scripts in English.
- Tests, CI, demo generator; `setup.py` renamed to `install.py`.

## 2.x: Video Audio Cleaner & Transcriber

- Three profiles (hybrid, classic, music suppression), FFT noise reduction, Faster-Whisper transcription.
