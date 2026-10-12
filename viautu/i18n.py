"""Bilingual interface. The source language of the UI texts is Dutch; translations_en.EN holds the
English translations.

Usage: tr("Tekst") or tr("Luidheid {v} LUFS").format(v=...). Missing translations fall back to the
Dutch text; tests/test_i18n.py checks that every tr() text has a translation.
"""

from .translations_en import EN

LANGUAGES = {"nl": "Nederlands", "en": "English"}
_lang = "nl"


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else "nl"


def language():
    return _lang


def tr(text):
    if _lang == "en":
        return EN.get(text, text)
    return text
