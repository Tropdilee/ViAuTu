import numpy as np
import pytest

from viautu.dsp import chain_response_db, response_db, speech_reference_db
from viautu.settings import PRESETS, ChainSettings, EqBand


def test_peak_band_reaches_gain_at_center():
    assert response_db("peak", 2500, 48000, [2500], 6.0, 1.2)[0] == pytest.approx(6.0, abs=0.01)


def test_highpass_is_minus_3db_at_cutoff():
    assert response_db("highpass", 100, 48000, [100])[0] == pytest.approx(-3.01, abs=0.05)


def test_shelves_reach_gain_far_from_corner():
    assert response_db("lowshelf", 200, 48000, [20], -4.0, 0.7)[0] == pytest.approx(-4.0, abs=0.2)
    assert response_db("highshelf", 4000, 48000, [20000], 3.0, 0.7)[0] == pytest.approx(3.0, abs=0.2)


def test_flat_chain_is_flat():
    s = ChainSettings()
    s.highpass_enabled = False
    s.eq_enabled = False
    assert np.allclose(chain_response_db(s, [100, 1000, 10000]), 0.0)


def test_speech_reference_falls_with_frequency():
    ref = speech_reference_db([250, 1000, 4000])
    assert ref[0] > ref[1] > ref[2]


def test_settings_roundtrip():
    s = ChainSettings()
    s.pre_gain_db = 12.5
    s.eq_bands[2].gain = 7.0
    s2 = ChainSettings.from_dict(s.to_dict())
    assert s2 == s


def test_from_dict_ignores_garbage():
    s = ChainSettings.from_dict({"unknown": 1, "eq_bands": [{"bad": True}], "comp_ratio": 5.0})
    assert s.comp_ratio == 5.0
    assert len(s.eq_bands) == 4 and isinstance(s.eq_bands[0], EqBand)
    assert ChainSettings.from_dict(None) == ChainSettings()


@pytest.mark.parametrize("name", list(PRESETS))
def test_presets_build(name):
    s = PRESETS[name]()
    assert isinstance(s, ChainSettings)
    assert s != ChainSettings()
