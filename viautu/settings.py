"""All settings of the audio chain, plus presets."""

import copy
from dataclasses import asdict, dataclass, field, fields


@dataclass
class EqBand:
    name: str
    kind: str          # "peak", "lowshelf" or "highshelf"
    freq: float
    gain: float = 0.0
    q: float = 1.0
    enabled: bool = True


def default_bands():
    return [
        EqBand("Body", "lowshelf", 180.0, 0.0, 0.7),
        EqBand("Modder", "peak", 380.0, -3.0, 1.4),
        EqBand("Presence", "peak", 2400.0, 4.0, 1.2),
        EqBand("Helderheid", "highshelf", 5500.0, 0.0, 0.7),
    ]


@dataclass
class ChainSettings:
    # Input
    pre_gain_db: float = 0.0
    mono: bool = True

    # Repair
    declip: bool = False
    declick: bool = False
    hum_enabled: bool = False
    hum_freq: int = 50
    hum_harmonics: int = 3

    # Filters
    highpass_enabled: bool = True
    highpass_hz: float = 100.0
    highpass_steep: bool = False      # 24 dB/oct instead of 12
    lowpass_enabled: bool = False
    lowpass_hz: float = 12000.0

    # Noise reduction: "off", "fft", "rnn", "rnn+fft"
    denoise_mode: str = "fft"
    fft_reduction_db: float = 10.0
    noise_floor_db: float = -50.0
    track_noise: bool = True
    rnn_model: str = "std"
    rnn_mix: float = 0.85
    fft_smoothing: int = 8             # afftdn gain smoothing: less "musical noise"
    # Noise print: learn the noise from a pause in this file (start/length are set by the analysis)
    noise_print: bool = True
    noise_sample_start: float = 0.0
    noise_sample_len: float = 0.0

    # Expander / gate between sentences
    gate_enabled: bool = False
    gate_threshold_db: float = -50.0
    gate_range_db: float = 12.0

    # Equalizer
    eq_enabled: bool = True
    eq_bands: list = field(default_factory=default_bands)

    # Dynamics
    limiter_enabled: bool = True       # tames bangs before the compressor
    limiter_ceiling_db: float = -8.0
    comp_enabled: bool = True
    comp_threshold_db: float = -28.0
    comp_ratio: float = 3.0
    comp_attack_ms: float = 15.0
    comp_release_ms: float = 250.0
    comp_knee_db: float = 6.0

    # Leveler: "off", "dynaudnorm", "speechnorm"
    leveler_mode: str = "dynaudnorm"
    leveler_strength: float = 50.0     # 0-100
    leveler_threshold_db: float = -55.0

    # Colour
    deesser_enabled: bool = False
    deesser_intensity: float = 0.4
    exciter_enabled: bool = False
    exciter_amount: float = 1.5
    exciter_freq: float = 3000.0

    # Mastering
    master_enabled: bool = False
    master_tilt_db: float = 0.0        # - = warmer, + = brighter (pivot ~1 kHz)
    master_multiband: float = 0.0      # 0-100: gentle 3-band compression
    master_warmth: float = 0.0         # 0-100: soft saturation

    # Final loudness
    loudness_enabled: bool = True
    target_lufs: float = -16.0
    true_peak_db: float = -1.5

    # Export
    sample_rate: int = 48000
    output_channels: str = "mono"      # "mono" or "stereo"
    audio_bitrate_k: int = 160
    video_codec: str = "h264"          # only used when cuts force re-encoding: "h264" or "hevc"
    video_quality: int = 20            # CRF: lower = better and larger

    def copy(self):
        return copy.deepcopy(self)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        s = cls()
        if not isinstance(data, dict):
            return s
        known = {f.name for f in fields(cls)}
        for key, value in data.items():
            if key == "eq_bands" and isinstance(value, list):
                bands = []
                for b in value:
                    try:
                        bands.append(EqBand(**b))
                    except TypeError:
                        pass
                if len(bands) == len(default_bands()):
                    s.eq_bands = bands
            elif key in known:
                setattr(s, key, value)
        return s


@dataclass
class TranscribeSettings:
    enabled: bool = False
    model: str = "small"
    language: str = "nl"       # "auto" for automatic detection
    timestamps: bool = True
    srt: bool = True


def _preset_balanced():
    s = ChainSettings()
    s.highpass_hz = 110
    s.fft_reduction_db = 8.5
    s.noise_floor_db = -45
    b = s.eq_bands
    b[1].freq, b[1].gain, b[1].q = 450, -3.5, 1.8
    b[2].freq, b[2].gain, b[2].q = 2400, 4.0, 1.3
    b[3].freq, b[3].gain = 3200, 2.0
    s.comp_threshold_db, s.comp_ratio, s.comp_release_ms = -24, 3.5, 350
    s.leveler_strength = 55
    return s


def _preset_classic():
    s = ChainSettings()
    s.highpass_hz = 160
    s.fft_reduction_db = 10
    s.noise_floor_db = -45
    b = s.eq_bands
    b[1].freq, b[1].gain, b[1].q = 450, -3.5, 1.8
    b[2].freq, b[2].gain, b[2].q = 2200, 5.0, 1.5
    s.comp_threshold_db, s.comp_ratio, s.comp_release_ms = -24, 4.0, 250
    s.leveler_strength = 75
    return s


def _preset_music_cut():
    s = ChainSettings()
    s.highpass_hz = 160
    s.fft_reduction_db = 11
    s.noise_floor_db = -45
    b = s.eq_bands
    b[1].freq, b[1].gain, b[1].q = 600, -3.0, 1.5
    b[2].freq, b[2].gain, b[2].q = 2800, 5.0, 1.3
    b[0].freq, b[0].gain = 150, -2.0
    s.comp_threshold_db, s.comp_ratio, s.comp_release_ms = -22, 4.0, 400
    s.leveler_strength = 40
    return s


def _preset_podcast():
    s = ChainSettings()
    s.highpass_hz = 80
    s.denoise_mode = "rnn"
    s.rnn_mix = 0.7
    s.eq_bands[1].gain = -2.0
    s.eq_bands[2].gain = 2.5
    s.eq_bands[3].gain = 1.5
    s.deesser_enabled = True
    s.leveler_strength = 35
    return s


# Loudness targets per platform: (LUFS, true peak dBTP)
LOUDNESS_TARGETS = {
    "YouTube / online video": (-14.0, -1.0),
    "Instagram / TikTok / Facebook": (-14.0, -1.0),
    "Podcast (Spotify, Apple)": (-16.0, -1.0),
    "Spraak (aanbevolen)": (-16.0, -1.5),
    "Omroep / TV (EBU R128)": (-23.0, -1.0),
    "Streaming dialoog (Netflix)": (-27.0, -2.0),
}


PRESETS = {
    "Gebalanceerd & Helder": _preset_balanced,
    "Klassieke Directe Boost": _preset_classic,
    "Extra Muziekonderdrukking": _preset_music_cut,
    "Podcast / Studio": _preset_podcast,
}
