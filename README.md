# ViAuTu Studio

**Make speech in videos intelligible.** ViAuTu Studio analyses the audio of a video, works out *why*
the voices are hard to understand, chooses the settings to fix it, and rebuilds the soundtrack. Built for
real-world recordings: bodycams, dashcams, phones, meetings and interviews. It can also record, cut video,
transcribe and process whole folders, all on your own computer.

[Nederlandse versie](README.nl.md) · License: GPL-3.0-or-later · Windows, macOS, Linux · Intel/AMD and ARM64 ·
**[Download the latest version](https://github.com/Tropdilee/ViAuTu/releases/latest)**

![ViAuTu Studio: analysis, spectrum and EQ, findings](docs/screenshot_en.png)

## New in 3.2

- **Record** from a microphone with a live peak meter: peak hold, a CLIP light, 20 seconds of history and
  headphone monitoring. The recording opens for analysis when you stop.
- **Projects** (`.viautu`) keep a video or recording together with its settings, cuts and recordings.
- **Every language:** Dutch and English are built in, and View → Language → Install language… adds about 100
  more.
- **ARM64 everywhere:** native installers for Windows on ARM (Snapdragon, Surface), Macs with an Apple chip, and
  Linux on Raspberry Pi 4/5, ARM boards, ARM laptops and ARM servers.
- **System check** before installing and on first start, with a light mode for slower computers. Which
  devices run it well: [docs/DEVICES.md](docs/DEVICES.md).
- **Release notes and an About window** in the Help menu that describe every feature.

<p align="center">
  <img src="docs/screenshot_record_en.png" width="49%" alt="Record view with live peak meter">
  <img src="docs/screenshot_editor_en.png" width="49%" alt="Video editing: timeline with a cut">
</p>

What changed in each version: [RELEASE_NOTES.md](RELEASE_NOTES.md), also in the app under Help → Release notes.

## What it does

- **One-click analysis.** It measures loudness (EBU R128) and detects speech with a neural voice detector (Silero VAD).
  It also measures noise floor and signal-to-noise ratio, real audio bandwidth, voice pitch, mains hum,
  clipping, bangs and clicks, and the level spread between voices. The tonal balance is compared with the
  standard speech spectrum from ANSI S3.5 (the Speech Intelligibility Index standard).
- **Explained recommendations.** Every finding is listed together with the action it caused, for example:
  *"The 1–4 kHz range (consonants) is 17 dB below normal speech → presence +9 dB around 2.5 kHz."*
- **AI tuning (optional).** It renders variations of the settings on an excerpt and lets Microsoft's
  [DNSMOS](viautu/models/README.md) speech-quality model rate them, then keeps the winner.
- **A professional audio chain**, every stage switchable and adjustable:
  input gain → declipper/declicker → low cut and hum notches → noise reduction (spectral FFT, neural RNNoise or both) →
  expander → 4-band EQ → peak limiter → compressor → leveler → de-esser/exciter → mastering → two-pass loudness
  normalisation.
- **Noise print.** The noise reduction learns the background from a pause in your recording, and a noise
  monitor lets you hear exactly what it removes.
- **Interactive spectrum and EQ.** Drag the EQ nodes on top of the measured speech spectrum, next to the
  reference speech spectrum and the predicted and measured result. Zoom, and switch layers on and off.
- **A/B preview.** Switch between original and processed without a gap, at matched loudness. Meters show the
  before/after values for loudness, SNR, consonant shortfall, level spread and DNSMOS quality.
- **Mastering and platform loudness.** Tone tilt, multiband compression and warmth; loudness targets for
  YouTube, podcasts, TV and streaming.
- **Video editing.** Cut out parts, keep only a selection or remove long pauses automatically, on a timeline
  with thumbnails and the waveform.
- **Picture untouched when possible.** Without cuts the video stream is copied, never re-encoded; only the
  sound is rebuilt. With cuts the picture is re-encoded (H.264 or H.265) so the cuts are exact.
- **Recording and projects.** Record from a microphone with a live level meter, and keep a recording or video
  with its settings and cuts in a `.viautu` project.
- **Transcription.** Whisper (faster-whisper) produces a text file and SRT subtitles.
- **Batch processing.** Process a whole folder, each file with its own analysis.
- **Your language.** Dutch and English are built in and switch live; about 100 more can be installed
  (machine-translated online; only the app's own texts are sent).
- **Private.** Everything runs on your own computer; your files go nowhere.

<p align="center">
  <img src="docs/screenshot_chain_en.png" width="49%" alt="The audio chain">
  <img src="docs/about_features_en.png" width="35%" alt="About ViAuTu Studio: features">
  <img src="docs/menu_audio_en.png" width="14%" alt="Audio menu">
</p>

## Installation

### Installers (recommended)

Download the installer for your system from the **Releases** page. Everything is included: Python, the
models and (except in the .deb) FFmpeg.

| System | File | How |
|---|---|---|
| Windows 10/11 (Intel/AMD) | `ViAuTu-Studio-…-Windows-x64-Setup.exe` | Run it. SmartScreen: *More info → Run anyway* (the installer is not code-signed) |
| Windows 11 on ARM (Snapdragon, Surface) | `ViAuTu-Studio-…-Windows-arm64-Setup.exe` | As above |
| macOS (Apple chip / Intel) | `ViAuTu-Studio-…-macOS-arm64.dmg` / `-x86_64.dmg` | Drag the app to Applications. First start: see [below](#first-start-on-a-mac) |
| Debian, Ubuntu, Kali, Mint | `viautu-studio_…_amd64.deb` | `sudo apt install ./viautu-studio_…_amd64.deb` (also installs FFmpeg) |
| Any Linux | `ViAuTu-Studio-…-x86_64.AppImage` | `chmod +x` the file and run it |
| Linux on 64-bit ARM: Raspberry Pi 4/5, RK3588 and other ARM boards, Jetson, ARM laptops and servers | `viautu-studio_…_arm64.deb` or `…-aarch64.AppImage` | As above. Needs a 64-bit system with glibc 2.39+ (Debian 13 / Ubuntu 24.04 or newer) |

#### First start on a Mac

The app is not notarised by Apple (that needs a paid Apple developer account), so macOS blocks it the first
time. Allow it once:

1. Double-click *ViAuTu Studio* in Applications. macOS says it can't verify the app: click *Done* (or *OK*).
2. Open **System Settings → Privacy & Security**, scroll down to the message about ViAuTu Studio and click
   **Open Anyway**. Confirm with your password or Touch ID.
3. From now on the app opens normally, until you install a new version.

On macOS 15 (Sequoia) and newer, right-click → *Open* no longer works for this. In Terminal, this does the
same as *Open Anyway*:

```bash
xattr -dr com.apple.quarantine "/Applications/ViAuTu Studio.app"
```

**Which devices run it well, and which have problems:** see [docs/DEVICES.md](docs/DEVICES.md). Every installer runs a system check and warns when a device falls short, but never blocks the installation. Weaker devices can use **View → Light mode**.

Every installer passed the app's built-in self-test before it was published. You can run the same test
on your machine: `viautu-studio --selftest`. To build the installers yourself, see
[packaging/README.md](packaging/README.md).

### From source

You need **Python 3.10+** and **FFmpeg** (including `ffprobe`).

#### Linux (Ubuntu, Debian, Kali, Mint, Fedora, Arch)

```bash
git clone https://github.com/Tropdilee/ViAuTu.git && cd ViAuTu
./setup_linux.sh
source .venv/bin/activate
python main.py
```

The script installs FFmpeg, Python venv support and `libxcb-cursor0` (needed by Qt 6.5+) when they are missing.

#### Windows

Double-click `setup_windows.bat`. It installs FFmpeg with `winget` when needed and creates the virtual environment.
Then run:

```bat
.venv\Scripts\activate
python main.py
```

#### macOS

```bash
./setup_macos.sh            # installs FFmpeg via Homebrew, creates .venv
source .venv/bin/activate
python main.py
```

As an alternative on any platform, `python install.py` installs the Python packages and tries to install
FFmpeg. `pip install .` installs a `viautu-studio` command.

## Usage

1. **Open** a video (or drop it on the window). The analysis starts automatically and applies the
   recommended settings.
2. Read the **Diagnosis** tab, then listen: press **Space**, and switch with **A** (original) / **B** (enhanced).
   Drag the preview window across the waveform to hear another passage.
3. Optional: click **✦ AI tuning**, or tweak modules in the **Chain** tab and the EQ graph.
4. Click **Export**. The output appears next to the original as `…_verbeterd.mp4`.

For many files, use the **Batch** tab (or *File → Add folder to batch*).

| Shortcut | Action |
|---|---|
| Ctrl+O / Ctrl+E | Open / export |
| Ctrl+R / Ctrl+Shift+R | Analyse again / AI tuning |
| Space, A, B | Play/pause, original, enhanced |
| F5 | Re-render preview |
| Ctrl+1 … 5 | Tabs |
| F1 | All shortcuts |

## How the analysis decides

| Measurement | Decision |
|---|---|
| Active speech level (speech parts only, ITU P.56-style) | Input gain to about −24 dBFS, then final normalisation to −16 LUFS |
| SNR, codec bitrate, digitally silent pauses | Noise reduction off / spectral / neural / both, plus an expander if noise is audible |
| Spectrum vs. ANSI S3.5 speech spectrum | Presence boost where consonants are missing, cuts where the sound is boomy or muddy |
| Real bandwidth (e.g. 8 kHz sources stop at 4 kHz) | EQ stays inside the band that actually contains signal |
| Voice pitch (lowest voice) | Low cut just below it: removes rumble without thinning the voice |
| Mains hum at 50/60 Hz | Notch filters on the hum and its harmonics |
| Bangs above the speech peaks | Peak limiter ceiling, so the leveler does not duck the voices |
| Level spread between voices | Compressor ratio and leveler strength. Silences below the noise level are not pumped up |
| Clipping | Declipper |

The **AI tuning** searches around that starting point: noise reduction, presence, mud/body correction and
dynamics. DNSMOS predicts how listeners would rate *quality*, which is related to intelligibility but not
the same thing. So the tuner may lower the presence boost by at most 40%, and only accepts changes that
improve the score by at least 0.03 (smaller differences are measurement noise). Scores are averaged over
several frame alignments, because a single DNSMOS measurement can be off by up to ±0.2.

Honest limits: missing frequencies (e.g. everything above 4 kHz in an 8 kHz recording) cannot be restored.
Strong reverberation and heavily distorted audio cannot be fully repaired either.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # ~470 tests, headless
python -m pyflakes viautu tests tools packaging main.py install.py
python tools/make_demo.py demo.mp4   # synthetic "bad recording" for testing and screenshots
python packaging/build.py            # installers for this platform (see packaging/README.md)
```

The demo generator synthesises two voices (one loud, one distant) with FFmpeg's `flite`. It makes them
quiet and muffled, adds noise and a door slam, then encodes at 8 kHz / 16 kbit/s. The tests check that the analysis finds
each of those problems. CI runs on GitHub Actions: `ci.yml` (lint and tests) and `release.yml` (installers for all platforms).

```
main.py                 start the app
viautu/
  app.py                main window, menus, presets, batch
  widgets.py            custom-drawn widgets: waveform, spectrum/EQ, meters, switches
  analyzer.py           analysis and recommendations
  optimizer.py          AI tuning with DNSMOS
  engine.py             FFmpeg filter chain, preview, export, transcription
  quality.py            DNSMOS P.835 scoring
  dsp.py                filter responses (identical to FFmpeg's biquads), reference speech spectrum
  i18n.py               language switching; translations_en.py holds the English texts
  selftest.py           headless self-test for installed builds (--selftest)
  models/               RNNoise and DNSMOS model files (see models/README.md)
packaging/              installers: PyInstaller spec, build script, Inno Setup, icons
tools/make_demo.py      synthetic demo recording
tests/                  pytest suite
```

## Support this project

ViAuTu Studio is free. If it is useful to you, you can
[buy me a coffee on Ko-fi](https://ko-fi.com/tropdilee). It helps me stay awake on those nights
when I can't let go and just have to hear it working. Support gives no extra features: everything stays
free for everyone. In the app you find the same link under Help → About ViAuTu Studio.

## Credits and licenses

ViAuTu Studio is free software under the **GNU General Public License v3.0 or later** (see [LICENSE](LICENSE)).

Built on [FFmpeg](https://ffmpeg.org), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper, Silero VAD), [NumPy](https://numpy.org)
and [ONNX Runtime](https://onnxruntime.ai). Bundled models: RNNoise (Xiph, BSD-3-Clause),
RNNoise models by Gregor Richards, and DNSMOS P.835 (© Microsoft, CC BY 4.0). See
[viautu/models/README.md](viautu/models/README.md) for details.
