# Building the installers

| Platform | Output | FFmpeg |
|---|---|---|
| Linux | `dist/viautu-studio_<version>_<amd64|arm64>.deb` (Debian, Ubuntu, Kali, Mint, Raspberry Pi OS) | system package (dependency) |
| Linux | `dist/ViAuTu-Studio-<version>-<x86_64|aarch64>.AppImage` (any distribution) | bundled |
| Windows | `dist/ViAuTu-Studio-<version>-Windows-<x64|arm64>-Setup.exe` | bundled |

The processor of the build machine decides the version: on an ARM64 machine (and with an ARM64 Python on
Windows) the ARM64 installers are built.
| macOS | `dist/ViAuTu-Studio-<version>-macOS-<arm64|x86_64>.dmg` | bundled |

## Automatically (GitHub Actions)

`.github/workflows/release.yml` builds all of them on GitHub's Linux, Windows and macOS machines, for Intel/AMD and for ARM64
(`ubuntu-24.04-arm`, `windows-11-arm`, `macos-15`).
It runs when you push a version tag, or when you start the workflow by hand ("Run workflow" on the Actions tab):

```bash
git tag v3.0.0
git push origin v3.0.0
```

The installers are attached to a **draft** release. Check it, then publish it on the Releases page.

## By hand

Installers can only be built on the platform they are for (PyInstaller does not cross-compile).

```bash
pip install -r requirements.txt -r requirements-build.txt
python packaging/build.py              # Linux: --only deb or --only appimage
python packaging/build.py --dev        # test build between releases: version <version>+git<count>.<commit>
```

Extra requirements: `dpkg-deb` for the .deb (standard on Debian-based systems), Inno Setup 6 on Windows
(`choco install innosetup`), and the Xcode command line tools on macOS (`codesign`, `hdiutil`).

What `build.py` does:

1. Renders the icons if they are missing (`make_icons.py`, from the same logo the app draws).
2. Downloads a static FFmpeg build (`fetch_ffmpeg.py`): BtbN builds for Windows/Linux, martin-riedl.de
   builds for macOS.
3. Freezes the app with PyInstaller (`viautu.spec`): Python, Qt, Whisper, ONNX Runtime and the models.
4. Runs the packaged app's **self-test** (`--selftest`): FFmpeg, analysis, RNNoise, DNSMOS, export,
   Whisper and Qt multimedia. The build stops if any check fails.
5. Packages it: `dpkg-deb`, `appimagetool`, Inno Setup (`windows/viautu.iss`) or `hdiutil`.

You can run the same self-test on any installed copy:

```bash
viautu-studio --selftest report.json                                      # Linux (.deb)
"/Applications/ViAuTu Studio.app/Contents/MacOS/ViAuTu Studio" --selftest report.json
```

## Notes

- **macOS:** the app is signed ad hoc, not with a paid Apple Developer ID, so it is not notarised.
  macOS blocks it the first time: open it once, then click *Open Anyway* in System Settings → Privacy &
  Security (right-click → *Open* no longer works on macOS 15 and newer). Or run
  `xattr -dr com.apple.quarantine "/Applications/ViAuTu Studio.app"`. The launch test in `release.yml` marks
  the app as downloaded first and logs how Gatekeeper judges it.
- **Windows:** the installer is not code-signed, so SmartScreen may show "Windows protected your PC".
  Choose *More info → Run anyway*. You can install for yourself only (no admin rights needed) or for all users.
  There is an optional *Open with ViAuTu Studio* entry in the right-click menu of video files.
- **AppImage:** make it executable (`chmod +x`) and run it. On systems without FUSE, use
  `./ViAuTu-Studio-*.AppImage --appimage-extract-and-run`.
- **Licenses:** the bundled FFmpeg is GPL (source: https://ffmpeg.org), see `ffmpeg/SOURCE.txt` inside the
  installation. The model licenses are listed in `viautu/models/README.md`.
