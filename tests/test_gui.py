"""Smoke test of the interface (headless): build, analyse a file, switch language, menus."""

import time

import pytest

from viautu import i18n


def pump(app, cond, timeout=120):
    t = time.time()
    while not cond() and time.time() - t < timeout:
        app.processEvents()
        time.sleep(0.02)
    return cond()


@pytest.fixture
def window(qapp):
    from viautu.app import MainWindow
    w = MainWindow()
    yield w
    w.close()


def find_action(w, text):
    for menu in w.menuBar().findChildren(type(w.menuBar().actions()[0].menu())):
        for a in menu.actions():
            if a.text().replace("&&", "\0").replace("&", "").replace("\0", "&") == text:
                return a
    raise KeyError(text)


@pytest.mark.parametrize("lang", ["nl", "en"])
def test_builds_in_both_languages(qapp, lang):
    from viautu.app import MainWindow
    i18n.set_language(lang)
    w = MainWindow()
    assert len(w.menuBar().actions()) == 8
    assert w.tabs.count() == 5
    assert w.tabs.tabText(0) == ("Diagnose" if lang == "nl" else "Diagnosis")
    w.close()


def test_open_analyse_switch_language(qapp, window, demo_file):
    w = window
    w.open_file(demo_file)
    assert pump(qapp, lambda: w.analysis is not None)
    assert w.findings and w.recommended is not None
    assert w.settings.pre_gain_db == w.recommended.pre_gain_db
    w.change_language("en")
    assert w.tabs.tabText(1) == "Chain"
    assert any("Loudness" in f.title for f in w.findings)
    assert w.wave.env is not None and w.spectrum.speech_db is not None


def test_menu_changes_settings(qapp, window):
    w = window
    before = w.settings.comp_enabled
    find_action(w, "Compressor").trigger()
    assert w.settings.comp_enabled is (not before)
    find_action(w, "Neuraal (RNNoise)").trigger()
    assert w.settings.denoise_mode == "rnn"
    find_action(w, "Omroep / TV (EBU R128)").trigger()
    assert w.settings.target_lufs == -23.0 and w.settings.loudness_enabled
    assert w.cmb_platform.currentData() == "Omroep / TV (EBU R128)"


def test_spectrum_zoom_and_layers(qapp, window):
    sp = window.spectrum
    sp.set_view(80, 8000)
    assert sp.zoomed() and abs(sp.view_lo - 80) < 1
    sp.zoom(0.5, 1000)
    assert sp.view_hi / sp.view_lo < 100
    sp.reset_view()
    assert not sp.zoomed()
    window.legend_toggles["noise"].setChecked(False)
    assert sp.layers["noise"] is False


def test_video_editor_cuts(qapp, window, demo_file):
    w = window
    w.open_file(demo_file)
    assert pump(qapp, lambda: w.analysis is not None)
    w.set_stage_page(1)
    dur = w._duration()
    w.timeline.set_selection((2.0, 4.0))
    w.edit_cut_selection()
    assert w.cuts == [(2.0, 4.0)]
    w.timeline.set_selection((3.0, 6.0))          # overlaps: merged with the first cut
    w.edit_cut_selection()
    assert w.cuts == [(2.0, 6.0)]
    w.edit_undo()
    assert w.cuts == [(2.0, 4.0)]
    w.edit_redo()
    w.edit_clear()
    assert w.cuts == []
    w.spn_pause.setValue(0.6)
    w.edit_remove_pauses()
    assert w.cuts and all(0 <= a < b <= dur for a, b in w.cuts)
    assert w.cut_list.count() == len(w.cuts)
