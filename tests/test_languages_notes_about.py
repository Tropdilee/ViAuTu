"""Installed languages, release notes and the About window."""

import json

import pytest

from viautu import i18n, language_installer as li, release_notes
from viautu.translations_en import EN


@pytest.fixture
def locales(tmp_path, monkeypatch):
    monkeypatch.setenv("VIAUTU_LOCALES_DIR", str(tmp_path))
    i18n.refresh()
    yield tmp_path
    monkeypatch.delenv("VIAUTU_LOCALES_DIR")
    i18n.refresh()
    i18n.set_language("nl")


def fake_translate(english, api_code, clearer=None):
    return f"[{api_code}] {english}"


def install(code="es", translate=fake_translate):
    w = li.LanguageDownloadWorker(code, "Español", "Spanish", code, translate=translate)
    result = []
    w.finished_install.connect(lambda complete, err: result.append((complete, err)))
    w.run()                      # synchronously, in this thread
    return result[0]


def test_install_use_and_remove(locales):
    assert install() == (True, "")
    data = json.loads((locales / "es.json").read_text(encoding="utf-8"))
    assert data["complete"] and len(data["texts"]) == len(EN)
    assert i18n.refresh()["es"] == "Español"
    i18n.set_language("es")
    assert i18n.tr("Openen") == "[es] Open"
    assert i18n.tr("tekst die niet bestaat") == "tekst die niet bestaat"
    li.remove_language("es")
    assert "es" not in i18n.LANGUAGES
    with pytest.raises(ValueError):
        li.remove_language("en")


def test_partial_install_resumes(locales):
    calls = []

    def flaky(english, api_code, clearer=None):
        calls.append(english)
        if len(calls) > 50:
            raise li.TranslationError("daily limit")
        return "x " + english
    ok_calls = 50
    complete, err = install("de", flaky)
    assert not complete and "daily limit" in err
    i18n.refresh()
    i18n.set_language("de")
    assert i18n.tr("Openen") in ("x Open", "Open")          # missing texts fall back to English
    calls.clear()
    assert install("de", fake_translate) == (True, "")
    data = json.loads((locales / "de.json").read_text(encoding="utf-8"))
    kept = {v for v in data["texts"].values() if v.startswith("x ")}
    assert len(kept) == ok_calls                                     # every finished translation was kept


def test_structure_is_protected(monkeypatch):
    seen = []

    def service(text, api_code):
        seen.append(text)
        return text.upper()
    monkeypatch.setattr(li, "_translate_text", service)
    out = li.translate_ui_text("Loudness {v} LUFS · peak <b>{p}</b> dBFS", "fr")
    assert "{v}" in out and "<b>{p}</b>" in out and all("{" not in s and "<" not in s for s in seen)
    assert li.translate_ui_text("FFmpeg", "fr") == "FFmpeg"
    monkeypatch.setattr(li, "_translate_text", lambda t, a: "broken {x}")
    assert li.translate_ui_text("Version {v}", "fr") == "Version {v}"     # damaged placeholder: English
    assert all(len(p.encode()) <= li.MAX_QUERY_BYTES for p in li._sentences("Word. " * 200))


def test_release_notes_file():
    from viautu import __version__
    sections = [s for s in release_notes.load_sections() if s[0] != "Unreleased"]
    assert sections[0][0] == __version__, "add the current version to RELEASE_NOTES.md"
    assert all(v != "3.3.0" for v, _, _ in sections)            # the template in the comment is skipped
    html = release_notes.to_html(sections[0][2])
    assert "<h3>New</h3>" in html and "<b>" in html and "<code>" in html


def test_dialogs_build(qapp):
    from viautu.about import AboutDialog, feature_groups
    from viautu.release_notes import ReleaseNotesDialog
    d = AboutDialog(None, lambda: None, lambda: None)
    assert sum(len(items) for _, items in feature_groups()) > 30
    d.close()
    r = ReleaseNotesDialog(None)
    assert r.version_box.count() == len(r.sections) + 1
    r.version_box.setCurrentIndex(r.version_box.count() - 1)     # all versions
    assert "3.0.0" in r.view.toPlainText()
    r.close()
