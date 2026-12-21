"""Multilingual interface. The source language of the UI texts is Dutch; translations_en.EN holds the
English translations. More languages can be installed from Language → Install language…: they are
machine-translated from the English texts and saved as JSON files in the user's data folder.

Usage: tr("Tekst") or tr("Luidheid {v} LUFS").format(v=...). Missing translations fall back to English
(installed languages) or to the Dutch text (English); tests/test_i18n.py checks that every tr() text has
an English translation.
"""

import json
import os
import sys
from pathlib import Path

from .translations_en import EN

BUILTIN = {"nl": "Nederlands", "en": "English"}
LANGUAGES = dict(BUILTIN)        # built in + installed, code -> native name; see refresh()
_lang = "nl"
_table = {}                      # texts of the current installed language


def locales_dir():
    """Folder with installed languages (one <code>.json per language)."""
    if os.environ.get("VIAUTU_LOCALES_DIR"):
        return Path(os.environ["VIAUTU_LOCALES_DIR"])
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "ViAuTu Studio" / "locales"


def read_language_file(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != "viautu-language" or not isinstance(data.get("texts"), dict):
        raise ValueError("not a ViAuTu language file")
    return data


def installed_languages():
    """{code: data} of the installed languages that can be read."""
    out = {}
    folder = locales_dir()
    if folder.is_dir():
        for f in sorted(folder.glob("*.json")):
            if f.stem in BUILTIN:
                continue
            try:
                out[f.stem] = read_language_file(f)
            except (OSError, ValueError):
                continue
    return out


def refresh():
    """Re-reads the installed languages (after installing or removing one)."""
    LANGUAGES.clear()
    LANGUAGES.update(BUILTIN)
    for code, data in sorted(installed_languages().items(), key=lambda kv: kv[1].get("name", kv[0]).lower()):
        LANGUAGES[code] = data.get("name") or code
    return LANGUAGES


def set_language(code):
    global _lang, _table
    if code not in LANGUAGES:
        refresh()
    _lang = code if code in LANGUAGES else "nl"
    _table = {}
    if _lang not in BUILTIN:
        try:
            _table = read_language_file(locales_dir() / f"{_lang}.json")["texts"]
        except (OSError, ValueError):
            _lang = "en"


def language():
    return _lang


def tr(text):
    if _lang == "nl":
        return text
    if _table:
        return _table.get(text) or EN.get(text, text)
    return EN.get(text, text)


refresh()
