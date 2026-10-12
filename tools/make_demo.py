#!/usr/bin/env python3
"""Creates a synthetic 'bad' demo recording (no private material) for screenshots and tests.

Two voices (one loud, one quiet and far away), muffled, very quiet, with some noise, a door slam,
8 kHz and 16 kbit/s AAC - similar to bodycam or dashcam recordings.

Usage:  python tools/make_demo.py demo.mp4
Requires FFmpeg with libflite (standard in the Ubuntu/Debian/Kali packages).
"""

import subprocess
import sys

LINES = [
    ("slt", 1.0, "Hello. Can you hear me in the back of the room? The meeting starts at nine o'clock."),
    ("rms", 0.35, "Yes, I can hear you, but only barely. Could you speak a little louder please?"),
    ("slt", 1.0, "Of course. Please bring the documents, and close the door behind you."),
    ("rms", 0.35, "All right. We will be there on time, and I will bring the reports as well."),
]


def has_flite():
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " flite " in out


def make_demo(path, video=True):
    inputs, chains = [], []
    for i, (voice, gain, text) in enumerate(LINES):
        inputs += ["-f", "lavfi", "-i", f"flite=text='{text}':voice={voice}"]
        chains.append(f"[{i}:a]aresample=16000,volume={gain},apad=pad_dur=0.7[s{i}]")
    n = len(LINES)
    concat = "".join(f"[s{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[speech]"
    degrade = (
        "[speech]adelay=800,highpass=f=120,lowpass=f=1700,equalizer=f=420:t=q:w=1.2:g=7,volume=-30dB[dry];"
        "anoisesrc=color=pink:amplitude=0.0012:seed=7:r=16000[noise];"
        "aevalsrc='0.12*sin(2*PI*90*t)*exp(-25*(t-14))*gt(t,14)*lt(t,14.4)':s=16000[slam];"
        "[dry][noise][slam]amix=inputs=3:duration=first:normalize=0,aresample=8000[out]"
    )
    graph = ";".join(chains) + ";" + concat + ";" + degrade
    cmd = ["ffmpeg", "-v", "error", "-y"] + inputs
    if video:
        cmd += ["-f", "lavfi", "-i", "color=c=0x141a24:s=1280x720:r=25"]
    cmd += ["-filter_complex", graph, "-map", "[out]"]
    if video:
        cmd += ["-map", f"{n}:v", "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    cmd += ["-ac", "1", "-c:a", "aac", "-b:a", "16k", str(path)]
    subprocess.run(cmd, check=True)
    return path


if __name__ == "__main__":
    if not has_flite():
        sys.exit("FFmpeg lacks libflite (filter 'flite').")
    print(make_demo(sys.argv[1] if len(sys.argv) > 1 else "demo.mp4"))
