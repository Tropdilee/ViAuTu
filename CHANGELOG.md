# Changelog

## 3.1.0

- Noise reduction: learns a noise print from a pause in the recording (afftdn sample mode), gain smoothing
  against musical noise, and neural + spectral for noisy files. On a phone recording (SNR 16 dB) the noise
  dropped 23 dB further than before and the DNSMOS score rose from 2.12 to 2.79.
- Noise monitor: B plays what the noise reduction removes.
- Fixed: the noise filters delayed the audio by up to 36 ms against the picture (and A against B in the
  preview). The chain's delay is now measured and compensated.
- Spectrum & EQ: zoom (scroll, drag, presets), layers you can switch on and off from the legend, a measured
  after-processing spectrum, a readout at the cursor and an EQ range of ±6 to ±24 dB.
- Video editing: player, timeline with thumbnails and waveform, in/out selection, cut out or keep only a
  selection, undo/redo, automatic removal of long pauses. Cuts are exact (the picture is re-encoded as H.264
  or H.265 only when something was cut).
- Mastering module (tone tilt, 3-band compression, warmth) and loudness targets per platform.
- macOS DMGs can be built on Linux (packaging/macos_dmg_from_linux.py).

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
