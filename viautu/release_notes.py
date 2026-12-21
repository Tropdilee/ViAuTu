"""Help → Release notes: shows a version's section of RELEASE_NOTES.md, formatted."""

import html
import re
from pathlib import Path

from PyQt6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout

from . import __version__
from . import theme as T
from .i18n import tr

NOTES = Path(__file__).resolve().parent.parent / "RELEASE_NOTES.md"
_HEADER = re.compile(r"^## (\S+)\s+[–-]\s+(.+?)\s*$", re.M)


def parse_notes(text):
    """[(version, date or description, body)], newest first as in the file."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    matches = list(_HEADER.finditer(text))
    return [(m.group(1), m.group(2), text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
             .strip("\n")) for i, m in enumerate(matches)]


def _inline(text):
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
    return re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", text)


def to_html(body):
    """Markdown subset of RELEASE_NOTES.md -> HTML: ### headings, - bullets, indented sub-bullets,
    continuation lines, **bold** and `code`."""
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(items) + "</ul>")
            items.clear()

    for line in body.splitlines():
        if not line.strip():
            continue
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if stripped.startswith("### "):
            flush()
            out.append(f"<h3>{_inline(stripped[4:])}</h3>")
        elif stripped.startswith("- "):
            style = " style='margin-left:20px'" if indent >= 2 else ""
            items.append(f"<li{style}>{_inline(stripped[2:])}</li>")
        elif items:                                   # continuation of the previous bullet
            items[-1] = items[-1][:-5] + " " + _inline(stripped) + "</li>"
        else:
            out.append(f"<p>{_inline(stripped)}</p>")
    flush()
    return "".join(out)


def load_sections(path=NOTES):
    try:
        return parse_notes(Path(path).read_text(encoding="utf-8"))
    except OSError:
        return []


class ReleaseNotesDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.sections = load_sections()
        self.setWindowTitle(tr("Release notes"))
        self.resize(760, 600)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Versie:")))
        self.version_box = QComboBox()
        for version, date, _body in self.sections:
            current = f"  ·  {tr('huidige versie')}" if version == __version__ else ""
            self.version_box.addItem(f"{version}  ({date}){current}", version)
        self.version_box.addItem(tr("Alle versies"), "*")
        self.version_box.currentIndexChanged.connect(self.show_selected)
        row.addWidget(self.version_box, 1)
        layout.addLayout(row)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultStyleSheet(f"h2 {{ color: {T.ACCENT}; }} h3 {{ color: {T.TEXT}; }} "
                                                  f"code {{ color: {T.ACCENT}; }} small {{ color: {T.TEXT_FAINT}; }}")
        layout.addWidget(self.view, 1)
        note = QLabel(tr("De release notes zijn in het Engels geschreven."))
        note.setObjectName("Faint")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Sluiten"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.version_box.setCurrentIndex(next((i for i, s in enumerate(self.sections) if s[0] == __version__), 0))
        self.show_selected()

    def show_selected(self):
        if not self.sections:
            self.view.setPlainText(tr("Geen release notes gevonden."))
            return
        wanted = self.version_box.currentData()
        chosen = self.sections if wanted == "*" else [s for s in self.sections if s[0] == wanted]
        self.view.setHtml("".join(f"<h2>ViAuTu Studio {v} <small>({d})</small></h2>{to_html(b)}" for v, d, b in chosen))
