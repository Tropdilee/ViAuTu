"""Every interface text must have an English translation with the same {placeholders}."""

import ast
import re
import string
from pathlib import Path

import pytest

from viautu import i18n
from viautu.translations_en import EN

PKG = Path(__file__).resolve().parent.parent / "viautu"


def literal_keys():
    keys = set()
    for f in PKG.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("tr", "_t") and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    keys.add(arg.value)
    return keys


def dynamic_keys():
    from viautu import app, engine, settings, widgets
    keys = set(settings.PRESETS) | {b.name for b in settings.default_bands()} | set(settings.LOUDNESS_TARGETS)
    keys |= {t for _, _, t, _ in widgets.SPECTRUM_LAYERS.values()} | {d for _, _, _, d in widgets.SPECTRUM_LAYERS.values()}
    keys |= {t for _, t in app.WHISPER_MODELS} | set(app.LANGUAGE_NAMES.values()) | set(engine.RNN_MODELS.values())
    keys |= {"Silero (neuraal)", "energie", "Audioketen toepassen", "Luidheid meten", "Video samenstellen",
             "Transcriberen", "Knippen", "aanbevolen"}
    src = (PKG / "optimizer.py").read_text(encoding="utf-8")
    keys |= set(re.findall(r'try_variants\("([^"]+)"', src))
    keys |= set(re.findall(r'\("([a-z][^"]*?)", (?:set_dn|lambda)', src))
    return keys


ALL_KEYS = sorted(literal_keys() | dynamic_keys())


def placeholders(text):
    return {f[1] for f in string.Formatter().parse(text) if f[1]}


@pytest.mark.parametrize("key", ALL_KEYS)
def test_has_english_translation(key):
    assert key in EN, f"Missing translation: {key!r}"
    assert placeholders(key) == placeholders(EN[key])


def test_no_stale_translations():
    stale = set(EN) - set(ALL_KEYS)
    assert not stale, f"Unused translations: {sorted(stale)}"


def test_switching():
    i18n.set_language("en")
    assert i18n.tr("Openen") == "Open"
    i18n.set_language("nl")
    assert i18n.tr("Openen") == "Openen"
    i18n.set_language("xx")
    assert i18n.language() == "nl"
