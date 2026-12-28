# ViAuTu Studio – Release notes

Every version of ViAuTu Studio, newest first. The app shows this file in **Help → Release notes**.

<!--
How to add a version: copy the block below to the top (under this comment), fill it in and remove the
sections you don't need. The heading must stay "## <version> – <YYYY-MM-DD>"; the app reads it.
Changes that are not released yet go under "## Unreleased – next version" at the top; rename that heading
to the version and date when you release.

## 3.3.0 – 2027-01-31

### New
- …

### Improved
- …

### Fixed
- …
-->

## Unreleased – next version

### Improved
- README (EN/NL): a "Support this project" section with the Ko-fi link, and a Sponsor button on the
  GitHub page (`.github/FUNDING.yml`).

### Fixed
- Building the macOS `.dmg` on GitHub sometimes failed with "Resource busy". It is now retried up to five
  times, and every installer build stops after 60 minutes instead of hanging.

## 3.2.1 – 2026-12-28

### New
- A **Support on Ko-fi** button in Help → About ViAuTu Studio (https://ko-fi.com/tropdilee).

### Improved
- The Record view shows the recordings folder with `~` for your home folder, and the live meter's history
  grows with the window.
- README: new screenshots of every view (made with `tools/screenshots.py`) and a "New in 3.2" section.
- README: the first start on a Mac is now explained with *Open Anyway* in System Settings → Privacy &
  Security; right-click → *Open* no longer works on macOS 15 and newer.
- The macOS launch test on GitHub marks the app as downloaded first and logs how Gatekeeper judges it.
- `packaging/build.py --dev` makes test builds with their own version (`<version>+git<count>.<commit>`, plus
  `.dirty` with uncommitted changes), so they don't collide with the released installer and always count up.

## 3.2.0 – 2026-12-21

### New
- **Recording.** A new Record view (F4): choose a microphone, mono or stereo, and the input volume.
  - A live meter shows the peak and average level, with a peak-hold line, a CLIP light that counts clips
    and a history of the last 20 seconds.
  - Optional monitoring through headphones.
  - Recordings are saved as WAV and open for analysis when you stop.
- **Projects** (`.viautu`): New, Open, Save and Save as in the File menu. A project keeps the video or
  recording, the settings, the cuts and the recordings. Unsaved changes show a dot and are asked about on
  closing.
- **Install a language.** View → Language → Install language… translates the interface into one of about 100
  languages, as in CubedCrypt. Only the app's own texts are sent to the translation service. Languages can
  be updated and removed again.
- **System check** on first start, in Help → System check… and as `viautu-studio --check`. It checks
  64-bit, memory, cores, speed, FFmpeg, the system version and disk space, and recognises Raspberry Pi
  models.
- **Warning before installing** in the Linux .deb and the Windows installer when a device falls short.
  It only warns: you can always install.
- **Light mode** (View menu) for weaker devices: switches off the AI quality score and AI tuning, which
  saves up to 1 GB of memory.
- **ARM64 on every system:** a native **Windows on ARM** installer (Snapdragon X and 8cx laptops, Surface),
  and **Linux ARM64** .deb and AppImage for Raspberry Pi 4/5, RK3588 and other ARM boards, Jetson Orin, ARM
  laptops and ARM servers. Macs with an Apple chip already had their own version.
- The system check recognises common ARM chips (Raspberry Pi, Rockchip, Amlogic, Allwinner, Jetson,
  Snapdragon, MediaTek) and warns when the x64 or Intel version runs emulated on an ARM computer.
- **Device list** in `docs/DEVICES.md`: which installer for which processor, and which ARM and x86 devices
  run well, have problems or are not suitable, and why.
- **Release notes** in the Help menu, from this file.
- **About ViAuTu Studio** now describes every feature, shows the version of the app, Python, Qt and
  FFmpeg, and links to the project page.

### Improved
- Small screens (down to 960 × 640): the views scroll instead of squeezing graphs together.

### Fixed
- The spectrum legend overlapped the graph on small screens.

## 3.1.0 – 2026-12-19

### New
- **Noise print:** noise reduction learns the noise from a pause in the recording, with gain smoothing
  against "musical noise", and neural plus spectral reduction for noisy files. On a phone recording
  (SNR 16 dB) the noise dropped 23 dB further than before and the DNSMOS score rose from 2.12 to 2.79.
- **Noise monitor:** B plays what the noise reduction removes.
- **Spectrum & EQ:** zoom (scroll, drag, presets), layers you can switch on and off from the legend, a
  measured after-processing spectrum, a readout at the cursor and an EQ range of ±6 to ±24 dB.
- **Video editing:** player, timeline with thumbnails and waveform, in/out selection, cut out or keep only a
  selection, undo/redo, automatic removal of long pauses. Cuts are exact; the picture is re-encoded as
  H.264 or H.265 only when something was cut.
- **Mastering** module (tone tilt, 3-band compression, warmth) and loudness targets per platform.

### Improved
- Installers are built on current GitHub runners and need FFmpeg 6.1 or newer; the macOS app gets a launch
  test with a screenshot on every build.

### Fixed
- The noise filters delayed the audio by up to 36 ms against the picture (and A against B in the preview).
  The delay of the chain is now measured and compensated.

## 3.0.0 – 2026-10-09

### New
- New interface: dark studio theme, waveform overview with speech detection, interactive spectrum/EQ graph,
  gapless A/B preview with level matching, before/after meters.
- Automatic analysis and recommendations: loudness, speech detection, SNR, bandwidth, pitch, hum,
  clipping, bangs, level spread, tonal balance against the ANSI S3.5 speech spectrum.
- AI tuning with DNSMOS P.835.
- Expanded audio chain: declipper, declicker, hum notches, neural noise reduction (RNNoise), expander,
  4-band EQ, peak limiter, compressor, leveler, de-esser, exciter, two-pass EBU R128 normalisation.
- Batch processing with an analysis per file.
- Transcription also writes SRT subtitles, with a language choice that includes automatic detection.
- Menu bar with the most-used settings, user presets and recent files.
- Dutch and English interface, switchable live.
- Installers (added 2026-10-12): Windows Setup.exe, macOS .dmg, Linux .deb and AppImage, with FFmpeg
  bundled (except in the .deb). Every build passes the built-in `--selftest` first.

### Improved
- Audio is processed at 48 kHz with the original channels (previously 16 kHz mono).
- No console windows on Windows; error output goes to a log file in installed builds; macOS "Open With".
- All code comments, docstrings and install scripts in English; tests, CI and a demo generator.

## 2.x – before 3.0

### New
- Video Audio Cleaner & Transcriber: three profiles (hybrid, classic, music suppression), FFT noise
  reduction and Faster-Whisper transcription.
