"""Filter responses (identical to FFmpeg's RBJ biquads) and the reference speech spectrum."""

import numpy as np

# Standard speech spectrum (ANSI S3.5-1997 / SII, normal vocal effort), dB per Hz
# per 1/3-octave band. Extrapolated below 160 Hz.
SPEECH_REF_FREQS = np.array([
    100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250,
    1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000,
], dtype=float)
SPEECH_REF_DB = np.array([
    27.0, 30.0, 32.41, 34.48, 34.75, 33.98, 34.59, 34.27, 32.06, 28.30, 25.01, 23.00,
    20.15, 17.32, 13.18, 11.55, 9.33, 5.31, 2.59, 1.13,
])


def speech_reference_db(freqs):
    """Reference speech spectrum (dB/Hz), interpolated on a log-frequency axis."""
    f = np.clip(np.asarray(freqs, dtype=float), SPEECH_REF_FREQS[0], SPEECH_REF_FREQS[-1])
    return np.interp(np.log10(f), np.log10(SPEECH_REF_FREQS), SPEECH_REF_DB)


def biquad(kind, f0, fs, gain_db=0.0, q=0.707):
    """RBJ cookbook coefficients, as FFmpeg uses them with width_type=q."""
    f0 = min(max(f0, 1.0), fs * 0.499)
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / fs
    cs, sn = np.cos(w0), np.sin(w0)
    alpha = sn / (2 * max(q, 1e-3))
    sa = 2 * np.sqrt(A) * alpha
    if kind == "peak":
        b = (1 + alpha * A, -2 * cs, 1 - alpha * A)
        a = (1 + alpha / A, -2 * cs, 1 - alpha / A)
    elif kind == "lowshelf":
        b = (A * ((A + 1) - (A - 1) * cs + sa), 2 * A * ((A - 1) - (A + 1) * cs), A * ((A + 1) - (A - 1) * cs - sa))
        a = ((A + 1) + (A - 1) * cs + sa, -2 * ((A - 1) + (A + 1) * cs), (A + 1) + (A - 1) * cs - sa)
    elif kind == "highshelf":
        b = (A * ((A + 1) + (A - 1) * cs + sa), -2 * A * ((A - 1) + (A + 1) * cs), A * ((A + 1) + (A - 1) * cs - sa))
        a = ((A + 1) - (A - 1) * cs + sa, 2 * ((A - 1) - (A + 1) * cs), (A + 1) - (A - 1) * cs - sa)
    elif kind == "highpass":
        b = ((1 + cs) / 2, -(1 + cs), (1 + cs) / 2)
        a = (1 + alpha, -2 * cs, 1 - alpha)
    elif kind == "lowpass":
        b = ((1 - cs) / 2, 1 - cs, (1 - cs) / 2)
        a = (1 + alpha, -2 * cs, 1 - alpha)
    elif kind == "notch":
        b = (1.0, -2 * cs, 1.0)
        a = (1 + alpha, -2 * cs, 1 - alpha)
    else:
        raise ValueError(kind)
    return b, a


def response_db(kind, f0, fs, freqs, gain_db=0.0, q=0.707):
    b, a = biquad(kind, f0, fs, gain_db, q)
    w = 2 * np.pi * np.asarray(freqs, dtype=float) / fs
    z1 = np.exp(-1j * w)
    z2 = z1 * z1
    h = (b[0] + b[1] * z1 + b[2] * z2) / (a[0] + a[1] * z1 + a[2] * z2)
    return 20 * np.log10(np.maximum(np.abs(h), 1e-9))


def chain_response_db(settings, freqs, fs=48000):
    """Total frequency response of filters + EQ (dynamics excluded)."""
    total = np.zeros(len(freqs))
    if settings.highpass_enabled:
        n = 2 if settings.highpass_steep else 1
        total += n * response_db("highpass", settings.highpass_hz, fs, freqs)
    if settings.lowpass_enabled:
        total += response_db("lowpass", settings.lowpass_hz, fs, freqs)
    if settings.eq_enabled:
        for band in settings.eq_bands:
            if band.enabled and abs(band.gain) > 0.01:
                total += response_db(band.kind, band.freq, fs, freqs, band.gain, band.q)
    return total


def log_freqs(lo=20.0, hi=20000.0, n=400):
    return np.logspace(np.log10(lo), np.log10(hi), n)
