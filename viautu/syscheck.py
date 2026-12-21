"""System check: will this computer run ViAuTu Studio well?

Used in three places: the app's first start (and Help -> System check), the command line
(`viautu-studio --check`) and, as a short shell version, the .deb installer (packaging/linux/preinst).
It only warns; it never stops anyone from using the app.
"""

import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import tr

# One core of an AMD Ryzen 5 3600 needs this long for the benchmark below (seconds).
REFERENCE_BENCH = 0.22
MIN_FFMPEG = (6, 1)
MIN_GLIBC = (2, 39)          # PyQt6 6.12 wheels in the Linux installers need glibc 2.39 or newer


@dataclass
class Check:
    level: str               # "ok", "warn" or "bad"
    title: str
    detail: str


@dataclass
class Report:
    checks: list = field(default_factory=list)
    device: str = ""
    ram_gb: float = 0.0
    cores: int = 0
    speed: float = 1.0       # how many times slower than the reference PC
    light_mode: bool = False  # recommended?

    @property
    def level(self):
        levels = [c.level for c in self.checks]
        return "bad" if "bad" in levels else "warn" if "warn" in levels else "ok"


def _ram_gb():
    try:
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024 / 1024
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout
            return int(out.strip()) / 1024 ** 3
        if os.name == "nt":
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEMSTAT()
            m.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.ullTotalPhys / 1024 ** 3
    except Exception:
        pass
    return 0.0


def device_name():
    for p in ("/proc/device-tree/model", "/sys/firmware/devicetree/base/model"):
        try:
            name = Path(p).read_bytes().rstrip(b"\0").decode(errors="replace").strip()
            if name:
                return name
        except OSError:
            pass
    if sys.platform == "darwin":
        out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout
        return out.strip() or "Mac"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def benchmark():
    """Single-core speed relative to the reference PC (1.0 = as fast, 4.0 = four times slower)."""
    import numpy as np
    x = np.random.default_rng(1).standard_normal(1 << 18).astype(np.float32)
    best = float("inf")
    for _ in range(3):
        t = time.perf_counter()
        for _ in range(40):
            np.fft.rfft(x)
        best = min(best, time.perf_counter() - t)
    return best / REFERENCE_BENCH


def _version(text):
    m = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def ffmpeg_version():
    if not shutil.which("ffmpeg"):
        return None, ""
    out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()
    line = out[0] if out else ""
    m = re.search(r"version\s+n?(\d+)\.(\d+)", line)
    full = re.search(r"version\s+(\S+)", line)    # "6.1.1-3ubuntu5", not the copyright text
    return ((int(m.group(1)), int(m.group(2))) if m else None), (full.group(1) if full else line)


def run(bench=True):
    """Builds the report. bench=False skips the 1-second speed test."""
    r = Report()
    r.device = device_name()
    machine = platform.machine().lower()
    bits64 = sys.maxsize > 2 ** 32 and machine in ("x86_64", "amd64", "arm64", "aarch64")
    if bits64:
        r.checks.append(Check("ok", tr("64-bit systeem ({m})").format(m=machine), tr("Vereist, en aanwezig.")))
    else:
        r.checks.append(Check("bad", tr("Geen 64-bit systeem ({m})").format(m=machine),
                              tr("ViAuTu Studio heeft een 64-bit systeem nodig (x86-64 of ARM64). Op een 32-bit "
                                 "systeem ontbreken onderdelen zoals ONNX Runtime.")))

    r.ram_gb = _ram_gb()
    if r.ram_gb >= 4 or not r.ram_gb:
        r.checks.append(Check("ok", tr("Geheugen {g} GB").format(g=f"{r.ram_gb:.1f}"), tr("Genoeg voor alle functies.")))
    elif r.ram_gb >= 1.8:
        r.light_mode = True
        r.checks.append(Check("warn", tr("Geheugen {g} GB").format(g=f"{r.ram_gb:.1f}"),
                              tr("Krap. De AI-kwaliteitsmeting en AI-afstemming gebruiken tot 1 GB; de lichte modus "
                                 "zet die uit. Open geen andere zware programma's tegelijk.")))
    else:
        r.light_mode = True
        r.checks.append(Check("bad", tr("Geheugen {g} GB").format(g=f"{r.ram_gb:.1f}"),
                              tr("Te weinig: de app kan vastlopen of worden afgesloten, zeker bij lange video's. "
                                 "Alleen met de lichte modus en korte opnames.")))

    r.cores = os.cpu_count() or 1
    if r.cores >= 4:
        r.checks.append(Check("ok", tr("{n} processorkernen").format(n=r.cores), tr("Genoeg.")))
    else:
        r.checks.append(Check("warn", tr("{n} processorkernen").format(n=r.cores),
                              tr("Verwerken, knippen en transcriberen duren langer.")))

    if bench:
        try:
            r.speed = benchmark()
            minute = 6 * r.speed      # export of one minute of video takes ~6 s on the reference PC
            if r.speed <= 1.5:
                text = tr("Vergelijkbaar met een moderne pc. Exporteren van 1 minuut video duurt ongeveer {s} s.").format(
                    s=f"{minute:.0f}")
            else:
                text = tr("Ongeveer {x}× zo traag als een moderne pc. Exporteren van 1 minuut video duurt ongeveer "
                          "{s} s.").format(x=f"{r.speed:.1f}", s=f"{minute:.0f}")
            if r.speed <= 4:
                r.checks.append(Check("ok", tr("Snelheid"), text))
            elif r.speed <= 12:
                r.checks.append(Check("warn", tr("Snelheid: traag"), text + " " + tr("AI-afstemming kan "
                                                                                     "meerdere minuten duren.")))
            else:
                r.light_mode = True
                r.checks.append(Check("bad", tr("Snelheid: zeer traag"), text + " " + tr("Gebruik de lichte modus "
                                                                                         "en korte fragmenten.")))
        except Exception as e:
            r.checks.append(Check("warn", tr("Snelheid"), tr("Niet gemeten: {e}").format(e=e)))

    ver, line = ffmpeg_version()
    if ver is None and not line:
        r.checks.append(Check("bad", tr("FFmpeg ontbreekt"), tr("Installeer FFmpeg 6.1 of nieuwer.")))
    elif ver is not None and ver < MIN_FFMPEG:
        r.checks.append(Check("bad", tr("FFmpeg {v} is te oud").format(v=f"{ver[0]}.{ver[1]}"),
                              tr("Nodig: 6.1 of nieuwer. Sommige filters ontbreken in oudere versies.")))
    else:
        r.checks.append(Check("ok", tr("FFmpeg"), tr("Versie {v}").format(v=line[:40]) if line else tr("aanwezig")))

    if sys.platform.startswith("linux"):
        name, ver = platform.libc_ver()
        v = _version(ver)
        if name == "glibc" and v and v < MIN_GLIBC:
            r.checks.append(Check("bad", tr("Systeem te oud (glibc {v})").format(v=ver),
                                  tr("De Linux-installatiepakketten hebben glibc 2.39 of nieuwer nodig: Ubuntu 24.04+, "
                                     "Debian 13+, Raspberry Pi OS op basis van Debian 13. Installeer anders vanaf de "
                                     "broncode.")))

    try:
        free = shutil.disk_usage(Path.home()).free / 1024 ** 3
        if free < 2:
            r.checks.append(Check("warn", tr("Weinig schijfruimte ({g} GB vrij)").format(g=f"{free:.1f}"),
                                  tr("Video's, previews en Whisper-modellen hebben ruimte nodig: houd minstens 2 GB vrij.")))
    except OSError:
        pass

    if "raspberry pi" in r.device.lower():
        m = re.search(r"raspberry pi (\d+)", r.device.lower())
        model = int(m.group(1)) if m else 0
        if model and model < 4:
            r.light_mode = True
            r.checks.append(Check("bad", r.device, tr("Te licht voor ViAuTu Studio: te weinig geheugen en rekenkracht. "
                                                     "Je kunt het proberen met de lichte modus, maar verwacht "
                                                     "vastlopers.")))
        elif model == 4:
            r.checks.append(Check("warn", r.device, tr("Werkt, maar traag. Gebruik bij voorkeur de lichte modus en "
                                                      "een actieve koeling.")))
        else:
            r.checks.append(Check("ok", r.device, tr("Geschikt; AI-afstemming duurt enkele minuten.")))
    return r


def text_report(r):
    marks = {"ok": "OK  ", "warn": "WARN", "bad": "BAD "}
    lines = [f"ViAuTu Studio - {tr('Systeemcontrole')}: {r.device}", ""]
    lines += [f"[{marks[c.level]}] {c.title}\n        {c.detail}" for c in r.checks]
    verdict = {"ok": tr("Deze computer is geschikt."),
               "warn": tr("Werkt, met beperkingen (zie hierboven)."),
               "bad": tr("Niet aanbevolen: de app kan traag zijn of vastlopen. Installeren mag wel.")}[r.level]
    lines += ["", verdict]
    if r.light_mode:
        lines.append(tr("Aanbevolen: lichte modus (Instellingen in het menu Beeld)."))
    return "\n".join(lines)


if __name__ == "__main__":
    print(text_report(run()))
