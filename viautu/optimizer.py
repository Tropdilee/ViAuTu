"""AI tuning: rate variations of the settings with DNSMOS and keep the best one."""

import subprocess
from dataclasses import dataclass, field

import numpy as np

from . import quality
from .i18n import tr
from .engine import (MODELS_DIR, NO_WINDOW, Cancelled, chain_inputs, chain_string, noise_print_active,
                     rnn_models_available)


@dataclass
class TuneStep:
    name: str
    choice: str
    scores: dict


@dataclass
class TuneReport:
    original: dict = None
    start: dict = None
    final: dict = None
    steps: list = field(default_factory=list)
    evaluations: int = 0


PREROLL = 2.0   # let adaptive filters (leveler, noise tracker) settle first


def _render(input_path, start, duration, settings, cancelled):
    """Renders an excerpt through the full chain (noise print and delay compensation included),
    or untouched when settings is None."""
    if cancelled():
        raise Cancelled()
    pre = min(PREROLL, start)
    if settings is None:
        args = ["-ss", f"{start - pre:.3f}", "-t", f"{duration + pre:.3f}", "-i", str(input_path),
                "-map", "0:a:0", "-vn", "-af", "aresample=16000"]
    else:
        args = chain_inputs(input_path, settings, start - pre, duration + pre, extra="aresample=16000")
    cmd = ["ffmpeg", "-nostdin", "-v", "error"] + args + ["-ac", "1", "-f", "f32le", "-"]
    res = subprocess.run(cmd, capture_output=True, cwd=str(MODELS_DIR), **NO_WINDOW)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.decode(errors="replace").strip()[-400:])
    x = np.frombuffer(res.stdout, dtype=np.float32)[int(pre * 16000):]
    return quality.normalize(x)


def robust_score(x):
    return quality.score(x)


def fine_tune(input_path, analysis, base, progress=None, log=None, cancelled=lambda: False):
    """Coordinate-wise search around the recommended settings. Returns (settings, report)."""
    log = log or (lambda t: None)
    if not quality.available():
        raise RuntimeError(tr("DNSMOS-model of onnxruntime ontbreekt."))
    dur_total = analysis.info.get("duration") or analysis.analysed_seconds
    duration = min(24.0, dur_total)
    start = analysis.preview_start if dur_total > duration else 0.0
    start = max(0.0, min(start, dur_total - duration))
    cache = {}
    report = TuneReport()
    plan_size = 13
    done = [0]

    def evaluate(s):
        key = f"{chain_string(s)}|noiseprint={noise_print_active(s)}"
        if key not in cache:
            cache[key] = robust_score(_render(input_path, start, duration, s, cancelled))
            report.evaluations += 1
            done[0] += 1
            if progress:
                progress(min(done[0] / plan_size, 0.98))
        return cache[key]

    def better(new, old):
        return new["ovrl"] > old["ovrl"] + 0.03 and new["sig"] > old["sig"] - 0.1

    report.original = robust_score(_render(input_path, start, duration, None, cancelled))
    best = base.copy()
    best_score = evaluate(best)
    report.start = best_score
    log(tr("Startpunt: OVRL {a} (origineel {b})").format(a=f"{best_score['ovrl']:.2f}", b=f"{report.original['ovrl']:.2f}"))

    def try_variants(step_name, variants):
        nonlocal best, best_score
        winner_label = "aanbevolen"
        for label, mutate in variants:
            cand = best.copy()
            mutate(cand)
            sc = evaluate(cand)
            log(f"  {tr(step_name)} · {tr(label)}: SIG {sc['sig']:.2f} BAK {sc['bak']:.2f} OVRL {sc['ovrl']:.2f}")
            if better(sc, best_score):
                best, best_score, winner_label = cand, sc, label
        report.steps.append(TuneStep(step_name, winner_label, dict(best_score)))

    # 1. Noise reduction: the largest effect on both voice (SIG) and background (BAK)
    dn = []

    def set_dn(mode, **kw):
        def f(s):
            s.denoise_mode = mode
            for k, v in kw.items():
                setattr(s, k, v)
        return f

    dn.append(("uit", set_dn("off", gate_enabled=False)))
    dn.append(("spectraal licht", set_dn("fft", fft_reduction_db=6.0)))
    dn.append(("spectraal sterk", set_dn("fft", fft_reduction_db=14.0)))
    if "std" in rnn_models_available():
        dn.append(("neuraal 85%", set_dn("rnn", rnn_model="std", rnn_mix=0.85)))
        dn.append(("neuraal + spectraal", set_dn("rnn+fft", rnn_model="std", rnn_mix=0.85, fft_reduction_db=10.0)))
    try_variants("Ruisonderdrukking", dn)

    # 2. Presence (intelligibility)
    p = best.eq_bands[2].gain

    def set_pres(g):
        def f(s):
            s.eq_bands[2].gain = g
        return f

    # DNSMOS measures perceived quality, not intelligibility. So presence may drop to at most 60% of the
    # recommendation; the AI must not polish away consonants in favour of a softer sound.
    lower = round(max(p * 0.6, p - 3, 0), 1)
    try_variants("Presence", [(f"{g:+.1f} dB", set_pres(g)) for g in sorted({lower, min(p + 3, 12)}) if g != p])

    # 3. Mud and body
    variants = []
    if best.eq_bands[1].gain < 0:
        variants.append(("modder-correctie uit", lambda s: setattr(s.eq_bands[1], "gain", 0.0)))
        variants.append(("modder-correctie half", lambda s: setattr(s.eq_bands[1], "gain", round(s.eq_bands[1].gain / 2, 1))))
    else:
        variants.append(("modder −3 dB", lambda s: setattr(s.eq_bands[1], "gain", -3.0)))
    if best.eq_bands[0].gain < 0:
        variants.append(("body-correctie uit", lambda s: setattr(s.eq_bands[0], "gain", 0.0)))
    try_variants("Klankbalans", variants)

    # 4. Dynamics
    try_variants("Dynamiek", [
        ("compressor uit", lambda s: setattr(s, "comp_enabled", False)),
        ("leveler zachter", lambda s: setattr(s, "leveler_strength", max(s.leveler_strength - 25, 10))),
    ])

    report.final = best_score
    if progress:
        progress(1.0)
    return best, report
