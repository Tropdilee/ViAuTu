"""Rooktest van de interface (zonder scherm): opbouwen, bestand analyseren, taal wisselen, menu's."""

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
    assert len(w.menuBar().actions()) == 7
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
    find_action(w, "Omroep −23").trigger()
    assert w.settings.target_lufs == -23.0 and w.settings.loudness_enabled
