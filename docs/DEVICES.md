# Which devices run ViAuTu Studio?

The heaviest parts are the AI quality score (DNSMOS, up to 1 GB of memory), AI tuning (the same model, many
times) and cutting video (the picture is re-encoded). Analysis and normal export are light: on one core of a
modern PC, a 40-second video is analysed in 1 second and exported in 3.

Every installer runs a **system check** and warns when a device falls short, but you can always install. In
the app: Help → System check, or `viautu-studio --check` in a terminal. On weak devices, switch on
**View → Light mode**: it removes the AI quality score and AI tuning, which saves up to 1 GB of memory.

The speeds below are estimates from the benchmark in the system check, not measurements on each device.

## Runs well

| Device | Installer | Notes |
|---|---|---|
| Windows 10/11 PC or laptop, 64-bit, 4 GB+ | `…-Windows-x64-Setup.exe` | Everything works |
| Mac with Apple chip (M1 and newer), macOS 14.4+ | `…-macOS-arm64.dmg` | Everything works; fast |
| Intel Mac, macOS 13.4+ | `…-macOS-x86_64.dmg` | Everything works |
| Linux PC, x86-64, 4 GB+, Ubuntu 24.04+ / Debian 13+ / Kali / Mint 22+ / Fedora 40+ | `.deb` (`amd64`) or AppImage (`x86_64`) | Everything works |
| **Raspberry Pi 5**, 4 or 8 GB, Raspberry Pi OS 64-bit based on Debian 13 | `.deb` (`arm64`) or AppImage (`aarch64`) | Everything works; AI tuning takes a few minutes. Use a cooler |
| Other 64-bit ARM computers with 4 GB+ (Rockchip RK3588 boards such as Orange Pi 5, Radxa Rock 5; NVIDIA Jetson Orin) | `.deb` (`arm64`) or AppImage (`aarch64`) | Comparable to a Pi 5 or faster. Needs a recent 64-bit distribution |

## Runs, with problems

You can install and use these, but expect what the description says.

| Device | Problem | Advice |
|---|---|---|
| **Raspberry Pi 4**, 4 or 8 GB | Works, but slowly: AI tuning can take 10 minutes or more, cutting video takes several times the video's length | Light mode; short clips; active cooling against throttling |
| Raspberry Pi 4 / Pi 5 with **2 GB** | Memory is tight: the AI quality score alone needs up to 1 GB | Light mode is a must; close other programs |
| PCs and laptops with **2–3 GB** memory | Same memory limit | Light mode |
| Old dual-core laptops (for example Intel Celeron, Atom, 2012–2016) | Slow processing and cutting | Light mode; patience |
| Mac with macOS older than 13.4 (Intel) or 14.4 (Apple chip) | The app does not start: its libraries need a newer macOS | Update macOS if the Mac supports it |
| Linux with **glibc older than 2.39** (Ubuntu 22.04, Debian 12, Raspberry Pi OS "Bookworm") | The `.deb` and AppImage will not start; the installer warns about this | Upgrade the system, or install from source (`setup_linux.sh`) |
| Windows on ARM (Surface Pro X, Snapdragon laptops) | No native version yet; the x64 installer runs through Windows' emulation, slower | Use the x64 installer |

## Not suitable

These devices can technically be tried (the installer only warns), but the app will be very slow or freeze.

| Device | Why |
|---|---|
| Raspberry Pi 3, Pi 3+, Pi 2, Pi Zero / Zero 2 W | 1 GB of memory or less and slow cores: not enough for Qt, FFmpeg and the AI models together |
| Any 32-bit system (32-bit Raspberry Pi OS, old 32-bit Windows) | Parts of the app (ONNX Runtime) do not exist for 32-bit |
| iPhone, iPad, Android phones and tablets | iOS and Android cannot install desktop apps like this one |
| Chromebooks | Only through the Linux environment (Crostini), with the limits of the table above |
