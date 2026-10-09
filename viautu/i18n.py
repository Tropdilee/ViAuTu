"""Tweetalige interface. Brontaal is Nederlands; translations_en.EN bevat de Engelse vertalingen.

Gebruik: tr("Tekst") of tr("Luidheid {v} LUFS").format(v=...). Ontbrekende vertalingen vallen terug
op het Nederlands; tests/test_i18n.py controleert dat elke tr()-tekst een vertaling heeft.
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
