"""Objective speech quality with DNSMOS P.835 (Microsoft, CC BY 4.0).

Predicts how listeners would rate speech (1-5):
  SIG = quality of the voice itself, BAK = background, OVRL = overall.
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
    """Sets the active (loudest half) level to level_db, for a fair comparison between variations."""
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
    """Returns {'sig', 'bak', 'ovrl'} for a 16 kHz mono float signal.

    The model works on frames of 160 samples and its output depends on where the frame boundaries
    fall (differences up to ±0.2). The score is therefore averaged over `phases` shifts within one
    frame. Differences smaller than ±0.03 between variations are noise.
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
    # Small batches: the network needs a lot of memory per window
    session = _get_session()
    raw = []
    for i in range(0, len(windows), 8):
        batch = np.stack(windows[i:i + 8]).astype(np.float32)
        raw.extend(session.run(None, {"input_1": batch})[0])
    scores = np.array([_polyfit(*r) for r in raw])
    sig, bak, ovrl = scores.mean(axis=0)
    return {"sig": float(sig), "bak": float(bak), "ovrl": float(ovrl)}
