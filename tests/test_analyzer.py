"""De demo-opname bevat bewust bekende problemen; de analyse moet ze allemaal terugvinden."""

import pytest

from viautu import analyzer, i18n, quality


def test_detects_injected_problems(demo_analysis):
    a = demo_analysis
    assert a.sample_rate == 8000
    assert a.integrated_lufs < -35                 # veel te zacht
    assert a.bandwidth_hz < 4100                   # 8 kHz-bron
    assert a.transient_count >= 1                  # deurklap
    assert a.mud_excess_db > 3                     # +7 dB bij 420 Hz
    assert a.speech_spread_db > 6                  # tweede stem 9 dB zachter


def test_finds_speech(demo_analysis):
    if demo_analysis.vad_method != "Silero (neuraal)":
        pytest.skip("Silero-VAD (faster-whisper) niet beschikbaar")
    assert len(demo_analysis.speech_segments) >= 3
    assert 0.5 < demo_analysis.speech_ratio < 0.95


def test_recommendation_fixes_them(demo_analysis):
    s, findings = analyzer.recommend(demo_analysis)
    assert s.pre_gain_db > 15
    assert s.eq_bands[2].gain > 0                  # presence omhoog
    assert s.eq_bands[1].gain < 0                  # modder omlaag
    assert s.limiter_enabled and s.leveler_mode == "dynaudnorm"
    assert s.denoise_mode == "off"                 # 16 kbit/s: niet filteren
    assert any(f.level == "bad" for f in findings)


def test_findings_in_both_languages(demo_analysis):
    _, nl = analyzer.recommend(demo_analysis)
    i18n.set_language("en")
    _, en = analyzer.recommend(demo_analysis)
    assert len(nl) == len(en)
    assert [f.title for f in nl] != [f.title for f in en]
    assert any("Loudness" in f.title for f in en)


def test_adapt_levels_keeps_sound_takes_levels(demo_analysis):
    rec, _ = analyzer.recommend(demo_analysis)
    base = analyzer.ChainSettings()
    base.eq_bands[2].gain = 11.0
    mixed = analyzer.adapt_levels(base, rec)
    assert mixed.eq_bands[2].gain == 11.0
    assert mixed.pre_gain_db == rec.pre_gain_db


@pytest.mark.skipif(not quality.available(), reason="DNSMOS-model of onnxruntime ontbreekt")
def test_dnsmos_scores_in_range(demo_file):
    sc = quality.score_file(demo_file)
    for k in ("sig", "bak", "ovrl"):
        assert 1.0 <= sc[k] <= 5.0
