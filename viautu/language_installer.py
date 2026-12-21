"""Language → Install language…: search a language and install it by machine-translating the English
interface texts online (MyMemory, as in CubedCrypt).

Only the app's own interface texts (translations_en.EN) are sent to the translation service, never file
names, recordings, settings or anything else from the computer. A language that could only be translated
partly (no internet, daily limit of the service) is saved as far as it got; missing texts appear in
English, and installing it again continues where it stopped. Installing again after an update of the app
only translates the new or changed texts.
"""

import html
import json
import os
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                             QVBoxLayout)

from . import __version__, i18n
from .i18n import tr
from .translations_en import EN

TRANSLATE_URL = "https://api.mymemory.translated.net/get"
REQUEST_TIMEOUT_S = 15
PARALLEL_REQUESTS = 4
MAX_QUERY_BYTES = 450            # the service refuses queries over 500 bytes

# (file code, English name, native name, code used by the translation service)
LANGUAGES = [
    ("af", "Afrikaans", "Afrikaans", "af"), ("sq", "Albanian", "Shqip", "sq"),
    ("am", "Amharic", "አማርኛ", "am"), ("ar", "Arabic", "العربية", "ar"),
    ("hy", "Armenian", "Հայերեն", "hy"), ("az", "Azerbaijani", "Azərbaycan", "az"),
    ("eu", "Basque", "Euskara", "eu"), ("be", "Belarusian", "Беларуская", "be"),
    ("bn", "Bengali", "বাংলা", "bn"), ("bs", "Bosnian", "Bosanski", "bs"),
    ("bg", "Bulgarian", "Български", "bg"), ("ca", "Catalan", "Català", "ca"),
    ("zh", "Chinese (Simplified)", "简体中文", "zh-CN"), ("zh-TW", "Chinese (Traditional)", "繁體中文", "zh-TW"),
    ("hr", "Croatian", "Hrvatski", "hr"), ("cs", "Czech", "Čeština", "cs"),
    ("da", "Danish", "Dansk", "da"), ("nl", "Dutch", "Nederlands", "nl"),
    ("en", "English", "English", "en"), ("eo", "Esperanto", "Esperanto", "eo"),
    ("et", "Estonian", "Eesti", "et"), ("fil", "Filipino", "Filipino", "tl"),
    ("fi", "Finnish", "Suomi", "fi"), ("fr", "French", "Français", "fr"),
    ("gl", "Galician", "Galego", "gl"), ("ka", "Georgian", "ქართული", "ka"),
    ("de", "German", "Deutsch", "de"), ("el", "Greek", "Ελληνικά", "el"),
    ("gu", "Gujarati", "ગુજરાતી", "gu"), ("ht", "Haitian Creole", "Kreyòl ayisyen", "ht"),
    ("ha", "Hausa", "Hausa", "ha"), ("he", "Hebrew", "עברית", "he"),
    ("hi", "Hindi", "हिन्दी", "hi"), ("hu", "Hungarian", "Magyar", "hu"),
    ("is", "Icelandic", "Íslenska", "is"), ("ig", "Igbo", "Igbo", "ig"),
    ("id", "Indonesian", "Bahasa Indonesia", "id"), ("ga", "Irish", "Gaeilge", "ga"),
    ("it", "Italian", "Italiano", "it"), ("ja", "Japanese", "日本語", "ja"),
    ("jv", "Javanese", "Basa Jawa", "jv"), ("kn", "Kannada", "ಕನ್ನಡ", "kn"),
    ("kk", "Kazakh", "Қазақ", "kk"), ("km", "Khmer", "ខ្មែរ", "km"),
    ("ko", "Korean", "한국어", "ko"), ("ku", "Kurdish", "Kurdî", "ku"),
    ("ky", "Kyrgyz", "Кыргызча", "ky"), ("lo", "Lao", "ລາວ", "lo"),
    ("la", "Latin", "Latina", "la"), ("lv", "Latvian", "Latviešu", "lv"),
    ("lt", "Lithuanian", "Lietuvių", "lt"), ("lb", "Luxembourgish", "Lëtzebuergesch", "lb"),
    ("mk", "Macedonian", "Македонски", "mk"), ("mg", "Malagasy", "Malagasy", "mg"),
    ("ms", "Malay", "Bahasa Melayu", "ms"), ("ml", "Malayalam", "മലയാളം", "ml"),
    ("mt", "Maltese", "Malti", "mt"), ("mi", "Maori", "Māori", "mi"),
    ("mr", "Marathi", "मराठी", "mr"), ("mn", "Mongolian", "Монгол", "mn"),
    ("my", "Myanmar (Burmese)", "မြန်မာ", "my"), ("ne", "Nepali", "नेपाली", "ne"),
    ("no", "Norwegian", "Norsk", "no"), ("ps", "Pashto", "پښتو", "ps"),
    ("fa", "Persian", "فارسی", "fa"), ("pl", "Polish", "Polski", "pl"),
    ("pt", "Portuguese", "Português", "pt"), ("pt-BR", "Portuguese (Brazil)", "Português (Brasil)", "pt-BR"),
    ("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa"), ("ro", "Romanian", "Română", "ro"),
    ("ru", "Russian", "Русский", "ru"), ("sm", "Samoan", "Gagana Samoa", "sm"),
    ("gd", "Scottish Gaelic", "Gàidhlig", "gd"), ("sr", "Serbian", "Српски", "sr"),
    ("sn", "Shona", "chiShona", "sn"), ("sd", "Sindhi", "سنڌي", "sd"),
    ("si", "Sinhala", "සිංහල", "si"), ("sk", "Slovak", "Slovenčina", "sk"),
    ("sl", "Slovenian", "Slovenščina", "sl"), ("so", "Somali", "Soomaali", "so"),
    ("es", "Spanish", "Español", "es"), ("su", "Sundanese", "Basa Sunda", "su"),
    ("sw", "Swahili", "Kiswahili", "sw"), ("sv", "Swedish", "Svenska", "sv"),
    ("tg", "Tajik", "Тоҷикӣ", "tg"), ("ta", "Tamil", "தமிழ்", "ta"),
    ("te", "Telugu", "తెలుగు", "te"), ("th", "Thai", "ไทย", "th"),
    ("tr", "Turkish", "Türkçe", "tr"), ("uk", "Ukrainian", "Українська", "uk"),
    ("ur", "Urdu", "اردو", "ur"), ("uz", "Uzbek", "Oʻzbek", "uz"),
    ("vi", "Vietnamese", "Tiếng Việt", "vi"), ("cy", "Welsh", "Cymraeg", "cy"),
    ("xh", "Xhosa", "isiXhosa", "xh"), ("yi", "Yiddish", "ייִדיש", "yi"),
    ("yo", "Yoruba", "Yorùbá", "yo"), ("zu", "Zulu", "isiZulu", "zu"),
]

# Placeholders ({v}), HTML tags, entities, line breaks and separators are never sent for translation.
_PROTECTED = re.compile(r"(\{[^}]*\}|<[^>]+>|&[a-z]+;|&#\d+;|\n| · | — | → |: | / )")
_LEADING_SYMBOLS = re.compile(r"^[^\w]*")
_TRAILING_SYMBOLS = re.compile(r"[^\w]*$")
# Names, units and abbreviations that are the same in every language.
_SAME_EVERYWHERE = re.compile(
    r"^(ViAuTu( Studio)?|FFmpeg|DNSMOS|RNNoise|Whisper|Silero|LUFS|LU|dBFS|dB|Hz|kHz|EQ|AI|WAV|MP4|H\.26[45]|"
    r"YouTube|Spotify|Apple|Podcast|TikTok|Instagram|Netflix|EBU R128|[A-Z0-9+./ -]+)$")
# Short texts that are ambiguous without context: the service gets the clearer wording on the right.
_CLEARER = {
    "Openen": "Open a file", "Opnemen": "Record audio", "Opname": "Audio recording", "Knippen": "Cut the video",
    "Keten": "Processing chain", "Batch": "Batch processing", "Log": "Activity log", "Stoppen": "Stop recording",
    "Bron": "Source file", "Exporteren": "Export the video", "Vernieuwen": "Refresh the list",
}


# Single words inside longer texts that need context ("clips" became "surgical staples").
_CORE_CLEARER = {"clips": "audio clipping", "Clips": "Audio clipping", "CLIP": "CLIP",
                 "peak": "peak level", "B": "B", "A": "A"}


class TranslationError(Exception):
    pass


def _translate_text(text, api_code):
    query = urllib.parse.urlencode({"q": text, "langpair": f"en|{api_code}"})
    req = urllib.request.Request(f"{TRANSLATE_URL}?{query}", headers={"User-Agent": "ViAuTu-Studio"})
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    status = str(data.get("responseStatus"))
    result = (data.get("responseData") or {}).get("translatedText") or ""
    if status != "200" or result.upper().startswith(("MYMEMORY WARNING", "QUERY LENGTH LIMIT")):
        raise TranslationError(data.get("responseDetails") or result or f"status {status}")
    return result


def clean_service_text(text):
    """Removes markup the service sometimes adds (<g id="2">…</g>), decodes entities and drops
    punctuation it adds at the end (our own punctuation is kept separately)."""
    text = html.unescape(re.sub(r"<[^>]{1,80}>", "", text))
    return _TRAILING_SYMBOLS.sub("", text.strip()) or text.strip()


def _sentences(text):
    """Splits text that is too long for one query at sentence ends."""
    if len(text.encode()) <= MAX_QUERY_BYTES:
        return [text]
    parts, current = [], ""
    for s in re.split(r"(?<=[.!?;:])\s+", text):
        if current and len((current + " " + s).encode()) > MAX_QUERY_BYTES:
            parts.append(current)
            current = s
        else:
            current = f"{current} {s}".strip()
    return parts + [current] if current else parts


def _translate_segment(segment, api_code):
    """Translates one piece of plain text, keeping its leading and trailing symbols and spaces."""
    if not re.search(r"[^\W\d_]", segment) or _SAME_EVERYWHERE.match(segment.strip()):
        return segment
    prefix = _LEADING_SYMBOLS.match(segment).group(0)
    suffix = _TRAILING_SYMBOLS.search(segment[len(prefix):]).group(0)
    core = segment[len(prefix):len(segment) - len(suffix)]
    if not core or _CORE_CLEARER.get(core) == core:
        return segment
    core = _CORE_CLEARER.get(core, core)
    out = " ".join(clean_service_text(_translate_text(s, api_code)) for s in _sentences(core))
    return prefix + out + suffix


def _same_capital(english, translated):
    """A title or button starts with a capital in English: the translation too."""
    first_en = next((c for c in english if c.isalpha()), "")
    for i, c in enumerate(translated):
        if c.isalpha():
            if first_en.isupper() and c.islower():
                return translated[:i] + c.upper() + translated[i + 1:]
            return translated
    return translated


def _structure(text):
    """What must survive translation unchanged: placeholders, tags and brackets."""
    return (sorted(re.findall(r"\{[^}]*\}", text)), re.findall(r"<[^>]+>", text),
            [c for c in text if c in "()"])


def translate_ui_text(english, api_code, clearer=None):
    """Translates one interface text. Returns English if the service damaged its structure."""
    if _SAME_EVERYWHERE.match(english):
        return english
    parts = _PROTECTED.split(clearer or english)
    result = "".join(p if not p or _PROTECTED.fullmatch(p) else _translate_segment(p, api_code) for p in parts)
    result = _same_capital(english, result)
    return result if _structure(result) == _structure(english) else english


def language_path(code):
    return i18n.locales_dir() / f"{code}.json"


def build_language(code, name, english_name, done, sources):
    """Language file contents. done: {english: translated}; sources: {key: english}."""
    texts = {k: done[e] for k, e in sources.items() if e in done}
    return {"format": "viautu-language", "version": 1, "code": code, "name": name, "english_name": english_name,
            "app_version": __version__, "auto_translated": True, "complete": len(texts) == len(sources),
            "texts": texts, "sources": {k: sources[k] for k in texts}}


def reusable(code):
    """{english: translated} from an earlier (partial or older) install of this language."""
    try:
        data = i18n.read_language_file(language_path(code))
    except (OSError, ValueError):
        return {}
    src = data.get("sources", {})
    return {src[k]: v for k, v in data["texts"].items() if k in src}


def save_language(data):
    path = language_path(data["code"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def remove_language(code):
    if code in i18n.BUILTIN:
        raise ValueError("built-in language")
    language_path(code).unlink(missing_ok=True)
    i18n.refresh()


class LanguageDownloadWorker(QThread):
    progress = pyqtSignal(int, int)           # done, total
    finished_install = pyqtSignal(bool, str)  # complete, error text ("" when complete)

    def __init__(self, code, name, english_name, api_code, translate=translate_ui_text):
        super().__init__()
        self.code, self.name, self.english_name, self.api_code = code, name, english_name, api_code
        self.translate = translate

    def run(self):
        sources = dict(EN)
        done = reusable(self.code)
        clearer = {EN[k]: v for k, v in _CLEARER.items() if k in EN}
        todo = sorted({e for e in sources.values() if e not in done})
        total = len(set(sources.values()))
        error = ""
        self.progress.emit(total - len(todo), total)
        try:
            if todo:   # one text first: fail fast without internet or for an unsupported language
                done[todo[0]] = self.translate(todo[0], self.api_code, clearer.get(todo[0]))
                self.progress.emit(total - len(todo) + 1, total)
            with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
                futures = {pool.submit(self.translate, e, self.api_code, clearer.get(e)): e for e in todo[1:]}
                for fut in as_completed(futures):
                    if self.isInterruptionRequested():
                        pool.shutdown(cancel_futures=True)
                        error = "cancelled"
                        break
                    try:
                        done[futures[fut]] = fut.result()
                    except Exception as e:      # quota or connection: keep what we have
                        pool.shutdown(cancel_futures=True)
                        error = str(e)
                        break
                    self.progress.emit(len(set(done) & set(sources.values())), total)
                # Requests that finished after the first error (or the cancel) still count.
                for fut, english in futures.items():
                    if fut.done() and not fut.cancelled() and fut.exception() is None:
                        done[english] = fut.result()
        except Exception as e:
            error = str(e)
        data = build_language(self.code, self.name, self.english_name, done, sources)
        if data["texts"]:
            save_language(data)
        self.finished_install.emit(data["complete"], "" if data["complete"] else (error or "incomplete"))


class LanguageSearchDialog(QDialog):
    """Searchable list of languages. Built-in languages are shown but cannot be picked."""

    def __init__(self, parent):
        super().__init__(parent)
        self.selected = None
        self.setWindowTitle(tr("Taal installeren"))
        self.setMinimumSize(460, 520)
        installed = i18n.installed_languages()
        layout = QVBoxLayout(self)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(tr("Typ om te zoeken (bijvoorbeeld Spanish, Español, es)…"))
        self.search_input.textChanged.connect(self.apply_filter)
        layout.addWidget(self.search_input)
        self.list = QListWidget()
        for code, english, native, api_code in sorted(LANGUAGES, key=lambda lang: lang[1]):
            note = ""
            if code in i18n.BUILTIN:
                note = "   ✓ " + tr("ingebouwd")
            elif code in installed:
                note = "   ✓ " + (tr("geïnstalleerd, kiezen om bij te werken") if installed[code].get("complete")
                                  else tr("deels geïnstalleerd, kiezen om af te maken"))
            item = QListWidgetItem(f"{english} — {native} ({code})" + note)
            item.setData(Qt.ItemDataRole.UserRole, (code, native, english, api_code))
            item.setData(Qt.ItemDataRole.UserRole + 1, f"{english} {native} {code}".lower())
            if code in i18n.BUILTIN:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
            self.list.addItem(item)
        self.list.itemSelectionChanged.connect(lambda: self.install_btn.setEnabled(bool(self.list.selectedItems())))
        self.list.itemDoubleClicked.connect(lambda _item: self.accept_selection())
        layout.addWidget(self.list)
        note = QLabel(tr("Vertalingen worden automatisch online gemaakt en kunnen fouten bevatten. Alleen de "
                         "teksten van de app worden verstuurd, nooit je bestanden of opnames."))
        note.setWordWrap(True)
        note.setObjectName("Faint")
        layout.addWidget(note)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton(tr("Annuleren"))
        cancel.clicked.connect(self.reject)
        self.install_btn = QPushButton(tr("Installeren"))
        self.install_btn.setProperty("variant", "primary")
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self.accept_selection)
        buttons.addWidget(cancel)
        buttons.addWidget(self.install_btn)
        layout.addLayout(buttons)
        self.search_input.setFocus()

    def apply_filter(self, text):
        words = text.lower().split()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(not all(w in item.data(Qt.ItemDataRole.UserRole + 1) for w in words))

    def accept_selection(self):
        items = self.list.selectedItems()
        if items:
            self.selected = items[0].data(Qt.ItemDataRole.UserRole)
            self.accept()
