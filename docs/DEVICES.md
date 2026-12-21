# Which devices run ViAuTu Studio?

The heaviest parts are the AI quality score (DNSMOS, up to 1 GB of memory), AI tuning (the same model, many
times) and cutting video (the picture is re-encoded). Analysis and normal export are light: on one core of a
modern PC, a 40-second video is analysed in 1 second and exported in 3.

Every installer runs a **system check** and warns when a device falls short, but you can always install. In
the app: Help → System check, or `viautu-studio --check` in a terminal. On weak devices, switch on
**View → Light mode**: it removes the AI quality score and AI tuning, which saves up to 1 GB of memory.

The speeds below are estimates from the benchmark in the system check, not measurements on each device.

## Which installer?

| Processor | Windows | macOS | Linux |
|---|---|---|---|
| Intel / AMD (x86-64) | `…-Windows-x64-Setup.exe` | `…-macOS-x86_64.dmg` | `…_amd64.deb` or `…-x86_64.AppImage` |
| ARM, 64-bit (ARM64 / AArch64) | `…-Windows-arm64-Setup.exe` | `…-macOS-arm64.dmg` | `…_arm64.deb` or `…-aarch64.AppImage` |
| ARM, 32-bit (ARMv7, ARMv6) | not possible | – | not possible (see below) |

Not sure which processor you have? On Linux, `uname -m` says `aarch64` for 64-bit ARM. On Windows:
Settings → System → About → *System type* ("ARM-based processor"). The x64 installer and the Intel Mac app
notice when they run on an ARM computer and point you to the faster ARM64 version.

## ARM devices

ViAuTu Studio runs natively on every 64-bit ARM computer with one of these systems:

- **Windows 11 on ARM**: native ARM64 installer.
- **macOS** on a Mac with an Apple chip: the arm64 .dmg.
- **Linux ARM64** with glibc 2.39 or newer: the `.deb` for Debian 13+, Ubuntu 24.04+, Raspberry Pi OS based on
  Debian 13 and Armbian on those; the AppImage for every other distribution, such as Fedora 40+, Arch Linux ARM
  and Manjaro ARM.

What matters is the chip and the memory, not the brand. The system check recognises the chips below and
also measures the speed of the device itself.

### Runs well

| Device | Chip | Installer | Notes |
|---|---|---|---|
| Mac with Apple chip (MacBook Air/Pro, iMac, Mac mini, Mac Studio; M1 and newer) | Apple M1–M4 | `macOS-arm64.dmg` | Fastest of all; everything works |
| Windows laptops with Snapdragon X (Copilot+ PCs from Microsoft Surface, Lenovo, HP, Dell, ASUS, Samsung, Acer) | Snapdragon X Elite / Plus | `Windows-arm64-Setup.exe` | Everything works; comparable to a modern PC |
| Windows on ARM with Snapdragon 8cx Gen 3 / Microsoft SQ3 (Surface Pro 9 5G, ThinkPad X13s, Windows Dev Kit 2023) | Snapdragon 8cx Gen 3 | `Windows-arm64-Setup.exe` | Everything works; AI tuning a bit slower |
| **Raspberry Pi 5**, Pi 500, Compute Module 5 (4 GB or more) | Broadcom BCM2712 | `arm64.deb` / `aarch64.AppImage` | Everything works; AI tuning takes a few minutes. Use a cooler |
| Rockchip RK3588 boards: Orange Pi 5 / 5 Plus / 5 Max, Radxa Rock 5, Khadas Edge 2, FriendlyELEC NanoPC-T6, Turing RK1 | Rockchip RK3588(S) | `arm64.deb` / `aarch64.AppImage` | Comparable to a Pi 5 or faster |
| NVIDIA Jetson Orin (Nano, NX, AGX) with a system based on Ubuntu 24.04 | NVIDIA Tegra Orin | `arm64.deb` / `aarch64.AppImage` | Fast enough. With JetPack 6 (Ubuntu 22.04) the installers don't start, see below |
| Linux on Snapdragon laptops (ThinkPad X13s, Snapdragon X) | Snapdragon | `arm64.deb` / `aarch64.AppImage` | Works where the Linux distribution supports the laptop's sound and graphics |
| ARM servers and cloud machines with a desktop: Ampere Altra, AWS Graviton, Oracle Ampere A1, Hetzner CAX | Neoverse | `arm64.deb` / `aarch64.AppImage` | Everything works; needs a graphical desktop (or VNC/remote desktop) |
| Newer ARM Chromebooks (MediaTek Kompanio 1200/838) | MediaTek | `arm64.deb` in the Linux environment | Works in the Linux development environment; sound through the Chromebook |

### Runs, with problems

You can install and use these, but expect what the description says.

| Device | Chip | Problem | Advice |
|---|---|---|---|
| **Raspberry Pi 4**, Pi 400, CM4 (4 or 8 GB) | Broadcom BCM2711 | Works, but slowly: AI tuning can take 10 minutes or more, cutting video takes several times the video's length | Light mode; short clips; active cooling against throttling |
| Pinebook Pro, Rock Pi 4, NanoPi M4, Orange Pi 4 | Rockchip RK3399 | About as fast as a Pi 4; Pinebook Pro has 4 GB | Light mode |
| Pine64 Quartz64, Radxa Zero 3, Orange Pi 3B, Rock 3 | Rockchip RK3566/RK3568 | Slower than a Pi 4 | Light mode; short clips |
| Odroid N2+, Khadas VIM3 | Amlogic S922X / A311D | Works, but slowly | Light mode |
| Odroid C4, Libre Computer boards, Android TV boxes running Armbian | Amlogic S905X3/X4 | Slow; TV boxes often have unreliable sound and graphics drivers | Light mode; preferably a real board |
| Orange Pi Zero 2/3, Pine A64, PinePhone | Allwinner H6/H616/H618/A64 | Slow, often only 1–2 GB of memory | Light mode is a must |
| NVIDIA Jetson Nano (4 GB) | Tegra X1 | Its newest official system is Ubuntu 18.04, far too old for the installers | Install from source on a newer community image |
| Jetson Orin with JetPack 6 | Tegra Orin | Ubuntu 22.04: glibc too old for the installers | Install from source, or upgrade once NVIDIA offers an Ubuntu 24.04 based JetPack for Orin |
| Linux on Apple Silicon (Asahi Linux, Fedora Asahi Remix) | Apple M1/M2 | Asahi uses 16 KB memory pages; some libraries in the AppImage may not start. Not tested | Use macOS with the arm64 .dmg, or install from source |
| Older ARM Chromebooks | MediaTek MT8183/MT8186, Snapdragon 7c | Slow and 4 GB of memory shared with ChromeOS | Light mode |
| NXP i.MX 8 boards | NXP i.MX 8M | Slow; graphics depend on the vendor's system | Light mode |
| **Any ARM device with 2 GB** of memory | – | The AI quality score alone needs up to 1 GB | Light mode is a must; close other programs |
| Raspberry Pi OS "Bookworm", Debian 12, Ubuntu 22.04, Armbian on those | – | glibc older than 2.39: the .deb and AppImage will not start; the installer warns about this | Upgrade the system, or install from source (`setup_linux.sh`) |
| Windows 10 on ARM | – | Qt, the interface library, supports Windows on ARM only on Windows 11, and Windows 10 on ARM cannot emulate x64 apps | Upgrade to Windows 11 |

### Not suitable

These devices can technically be tried (the Linux installer only warns), but the app will be very slow or
freeze, or it cannot run at all.

| Device | Why |
|---|---|
| Raspberry Pi 3, Pi 3+, Pi 2, Pi 1, Pi Zero / Zero W / Zero 2 W, CM3 | 1 GB of memory or less and slow cores: not enough for Qt, FFmpeg and the AI models together |
| 32-bit ARM systems (32-bit Raspberry Pi OS, ARMv7 boards such as BeagleBone, Allwinner H3, Odroid XU4, old Chromebooks) | The interface library (Qt / PyQt6) and ONNX Runtime do not exist for 32-bit ARM |
| Windows RT (Surface RT, Surface 2) | 32-bit ARM, no desktop apps |
| iPhone, iPad, Android phones and tablets | iOS, iPadOS and Android cannot install desktop apps like this one |
| Apple Watch, Android TV/Google TV, smart TVs | No desktop |

## Intel and AMD (x86-64)

### Runs well

| Device | Installer | Notes |
|---|---|---|
| Windows 10/11 PC or laptop, 64-bit, 4 GB+ | `…-Windows-x64-Setup.exe` | Everything works |
| Intel Mac, macOS 13.4+ | `…-macOS-x86_64.dmg` | Everything works |
| Linux PC, 4 GB+, Ubuntu 24.04+ / Debian 13+ / Kali / Mint 22+ / Fedora 40+ | `.deb` (`amd64`) or AppImage (`x86_64`) | Everything works |

### Runs, with problems

| Device | Problem | Advice |
|---|---|---|
| PCs and laptops with **2–3 GB** memory | The AI quality score alone needs up to 1 GB | Light mode |
| Old dual-core laptops (for example Intel Celeron, Atom, 2012–2016) | Slow processing and cutting | Light mode; patience |
| Mac with macOS older than 13.4 (Intel) or 14.4 (Apple chip) | The app does not start: its libraries need a newer macOS | Update macOS if the Mac supports it |
| Linux with **glibc older than 2.39** (Ubuntu 22.04, Debian 12) | The `.deb` and AppImage will not start; the installer warns about this | Upgrade the system, or install from source (`setup_linux.sh`) |

### Not suitable

| Device | Why |
|---|---|
| Any 32-bit system (old 32-bit Windows or Linux) | Parts of the app (ONNX Runtime) do not exist for 32-bit |
| Chromebooks with Intel/AMD | Only through the Linux environment (Crostini), with the limits above |
