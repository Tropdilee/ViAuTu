"""Objectieve spraakkwaliteit met DNSMOS P.835 (Microsoft, CC BY 4.0).

Voorspelt hoe luisteraars spraak zouden beoordelen (1-5):
  SIG = kwaliteit van de stem zelf, BAK = achtergrond, OVRL = totaal.
"""

import importlib.util
import threading

import numpy as np

from .engine import MODELS_DIR

MODEL_PATH = MODELS_DIR / "dnsmos_sig_bak_ovr.onnx"
SR = 16000
INPUT_LENGTH = 9.01

_session = None
_lock = threading.Lock()


def available():
    return MODEL_PATH.is_file() and importlib.util.find_spec("onnxruntime") is not None


def _get_session():
    global _session
    with _lock:
        if _session is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.log_severity_level = 3
            _session = ort.InferenceSession(str(MODEL_PATH), opts, providers=["CPUExecutionProvider"])
        return _session


def _polyfit(sig, bak, ovr):
    p_ovr = np.poly1d([-0.06766283, 1.11546468, 0.04602535])
    p_sig = np.poly1d([-0.08397278, 1.22083953, 0.0052439])
    p_bak = np.poly1d([-0.13166888, 1.60915514, -0.39604546])
    return float(p_sig(sig)), float(p_bak(bak)), float(p_ovr(ovr))


def normalize(x, level_db=-23.0):
    """Zet het actieve (luidste helft) niveau op level_db: eerlijke vergelijking tussen varianten."""
    x = np.asarray(x, dtype=np.float64)
    blk = 160
    n = len(x) // blk
    if n == 0:
        return x.astype(np.float32)
    rms = np.sqrt(np.mean(x[: n * blk].reshape(n, blk) ** 2, axis=1))
    active = rms[rms > np.percentile(rms, 50)]
    level = np.sqrt(np.mean(active ** 2)) if len(active) else 1e-9
    return np.clip(x * (10 ** (level_db / 20) / max(level, 1e-9)), -1, 1).astype(np.float32)


def score_file(path):
    from .engine import decode_audio
    return score(normalize(decode_audio(path, SR)))


def score(audio16k, phases=4, hop_s=2.0):
    """Geeft {'sig', 'bak', 'ovrl'} voor een 16 kHz mono float-signaal.

    Het model werkt met frames van 160 samples en de uitkomst hangt af van waar de framegrenzen
    vallen (verschillen tot ±0.2). Daarom gemiddeld over `phases` verschuivingen binnen één frame.
    Verschillen kleiner dan ±0.03 tussen varianten zijn ruis.
    """
    audio = np.asarray(audio16k, dtype=np.float32)
    if len(audio) < SR // 2:
        return None
    n = int(INPUT_LENGTH * SR)
    while len(audio) < n + 160:
        audio = np.concatenate([audio, audio])
    windows = []
    for ph in range(phases):
        shifted = audio[ph * 160 // phases:]
        hop = int(hop_s * SR)
        windows += [shifted[i: i + n] for i in range(0, max(len(shifted) - n, 0) + 1, hop)]
    # Kleine batches: het netwerk gebruikt per venster veel werkgeheugen
    session = _get_session()
    raw = []
    for i in range(0, len(windows), 8):
        batch = np.stack(windows[i:i + 8]).astype(np.float32)
        raw.extend(session.run(None, {"input_1": batch})[0])
    scores = np.array([_polyfit(*r) for r in raw])
    sig, bak, ovrl = scores.mean(axis=0)
    return {"sig": float(sig), "bak": float(bak), "ovrl": float(ovrl)}
