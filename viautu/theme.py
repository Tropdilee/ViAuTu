"""Colours and stylesheet of ViAuTu Studio."""

from PyQt6.QtGui import QColor, QFont

BG0 = "#0a0d13"      # window
BG1 = "#0f131b"      # panels
BG2 = "#151a24"      # cards
BG3 = "#1c2230"      # input fields
BG4 = "#252d3d"      # hover
BORDER = "#232a38"
BORDER_HI = "#334058"
TEXT = "#e8ebf2"
TEXT_DIM = "#8a93a6"
TEXT_FAINT = "#5b6478"
ACCENT = "#37d6c0"    # turquoise
ACCENT2 = "#7c8cff"   # violet blue
OK = "#4ade80"
WARN = "#f6b445"
BAD = "#ff6b6b"
INFO = "#60a5fa"

BAND_COLORS = ["#f59e0b", "#ef4444", "#37d6c0", "#a78bfa"]
HP_COLOR = "#60a5fa"

LEVEL_COLORS = {"ok": OK, "info": INFO, "warn": WARN, "bad": BAD}


def qc(hex_color, alpha=255):
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


def app_font(size=10):
    f = QFont()
    f.setFamilies(["Inter", "Segoe UI Variable", "Segoe UI", "SF Pro Text", "Noto Sans", "Ubuntu", "DejaVu Sans"])
    f.setPointSizeF(size)
    return f


def mono_font(size=9):
    f = QFont()
    f.setFamilies(["JetBrains Mono", "Cascadia Mono", "Fira Code", "Consolas", "DejaVu Sans Mono", "Monospace"])
    f.setPointSizeF(size)
    return f


STYLESHEET = f"""
* {{ outline: none; }}
QWidget {{ background: transparent; color: {TEXT}; }}
QMainWindow, QWidget#Root {{ background: {BG0}; }}
QToolTip {{ background: {BG3}; color: {TEXT}; border: 1px solid {BORDER_HI}; padding: 6px 8px; border-radius: 6px; }}

QFrame#Card {{ background: {BG2}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#Inspector {{ background: {BG1}; border-left: 1px solid {BORDER}; }}
QFrame#TopBar {{ background: {BG1}; border-bottom: 1px solid {BORDER}; }}
QFrame#StatusBar {{ background: {BG1}; border-top: 1px solid {BORDER}; }}
QFrame#Module {{ background: {BG2}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#Module[active="false"] {{ background: {BG1}; }}
QFrame#Finding {{ background: {BG2}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#Chip {{ background: {BG3}; border: 1px solid {BORDER}; border-radius: 9px; }}
QFrame#Divider {{ background: {BORDER}; max-height: 1px; min-height: 1px; }}

QLabel {{ background: transparent; }}
QLabel#H1 {{ font-size: 17pt; font-weight: 700; letter-spacing: 0.3px; }}
QLabel#H2 {{ font-size: 11.5pt; font-weight: 650; }}
QLabel#H3 {{ font-size: 10pt; font-weight: 650; }}
QLabel#Dim {{ color: {TEXT_DIM}; }}
QLabel#Faint {{ color: {TEXT_FAINT}; font-size: 8.5pt; }}
QLabel#Overline {{ color: {TEXT_DIM}; font-size: 8pt; font-weight: 700; letter-spacing: 1.4px; }}
QLabel#ChipText {{ color: {TEXT_DIM}; font-size: 8.5pt; }}

QPushButton {{
    background: {BG3}; border: 1px solid {BORDER_HI}; border-radius: 9px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: {BG4}; border-color: #3d4b66; }}
QPushButton:pressed {{ background: {BG2}; }}
QPushButton:disabled {{ color: {TEXT_FAINT}; border-color: {BORDER}; background: {BG2}; }}
QPushButton[variant="primary"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT}, stop:1 {ACCENT2});
    color: #06121a; border: none; padding: 8px 18px;
}}
QPushButton[variant="primary"]:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #5ce6d3, stop:1 #95a2ff);
}}
QPushButton[variant="primary"]:disabled {{ background: {BG3}; color: {TEXT_FAINT}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {TEXT_DIM}; }}
QPushButton[variant="ghost"]:hover {{ background: {BG3}; color: {TEXT}; }}
QPushButton[variant="ai"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2a1f4d, stop:1 #1b2c4d);
    border: 1px solid #5b4fc4; color: #cfc8ff;
}}
QPushButton[variant="ai"]:hover {{ border-color: #8b7fff; color: white; }}
QPushButton[variant="ai"]:disabled {{ background: {BG2}; border-color: {BORDER}; color: {TEXT_FAINT}; }}
QPushButton[variant="seg"] {{ border-radius: 0px; padding: 6px 14px; background: {BG3}; color: {TEXT_DIM}; }}
QPushButton[variant="seg"]:checked {{ background: {BG4}; color: {TEXT}; border-color: {ACCENT}; }}
QPushButton[pos="left"] {{ border-top-left-radius: 9px; border-bottom-left-radius: 9px; }}
QPushButton[pos="right"] {{ border-top-right-radius: 9px; border-bottom-right-radius: 9px; }}
QPushButton#Play {{
    border-radius: 21px; min-width: 42px; max-width: 42px; min-height: 42px; max-height: 42px; padding: 0px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {ACCENT}, stop:1 {ACCENT2}); border: none;
    color: #06121a; font-size: 14pt;
}}
QPushButton#Play:disabled {{ background: {BG3}; color: {TEXT_FAINT}; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {BG3}; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: {ACCENT}; selection-color: #06121a;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {BG3}; border: 1px solid {BORDER_HI}; border-radius: 8px; padding: 4px;
    selection-background-color: {BG4}; selection-color: {TEXT};
}}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: none; }}
QDoubleSpinBox#Value {{ background: {BG1}; border: 1px solid {BORDER}; font-weight: 600; padding: 3px 6px; }}

QSlider::groove:horizontal {{ height: 4px; background: {BG4}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 2px;
}}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER_HI}; }}
QSlider::handle:horizontal {{
    background: {TEXT}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; border: 2px solid {BG2};
}}
QSlider::handle:horizontal:hover {{ background: white; border-color: {ACCENT}; }}
QSlider::handle:horizontal:disabled {{ background: {TEXT_FAINT}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {BORDER_HI}; background: {BG3}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: none; }}
QCheckBox:disabled {{ color: {TEXT_FAINT}; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: transparent; color: {TEXT_DIM}; padding: 8px 14px; margin: 4px 2px; border-radius: 8px; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {BG3}; color: {TEXT}; }}
QTabBar::tab:hover:!selected {{ color: {TEXT}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BG4}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {BORDER_HI}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BG4}; border-radius: 3px; min-width: 30px; }}

QProgressBar {{ background: {BG3}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); border-radius: 4px;
}}

QPlainTextEdit#Log {{ background: {BG0}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; color: #a9b4c8; }}

QTableWidget {{
    background: {BG2}; border: 1px solid {BORDER}; border-radius: 10px; gridline-color: transparent;
    selection-background-color: {BG4}; selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 4px; border-bottom: 1px solid {BORDER}; }}
QHeaderView::section {{
    background: {BG1}; color: {TEXT_DIM}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px; font-weight: 700; font-size: 8.5pt;
}}
QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QMenuBar {{ background: {BG1}; color: {TEXT_DIM}; padding: 2px 10px; border-bottom: 1px solid {BORDER}; }}
QMenuBar::item {{ background: transparent; padding: 5px 10px; border-radius: 6px; }}
QMenuBar::item:selected {{ background: {BG3}; color: {TEXT}; }}
QMenuBar::item:pressed {{ background: {BG4}; color: {TEXT}; }}
QMenu {{ background: {BG2}; border: 1px solid {BORDER_HI}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 6px 28px 6px 24px; border-radius: 6px; color: {TEXT}; }}
QMenu::item:selected {{ background: {BG4}; }}
QMenu::item:disabled {{ color: {TEXT_FAINT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 6px; }}
QMenu::indicator:checked {{ background: {ACCENT}; border-radius: 4px; }}
QMenu::indicator:unchecked {{ background: transparent; }}
QMenu::right-arrow {{ width: 8px; height: 8px; }}
QMessageBox {{ background: {BG2}; }}
QDialog {{ background: {BG2}; }}
QTextBrowser, QListWidget {{ background: {BG0}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px;
    selection-background-color: {ACCENT}; selection-color: #0b0f17; }}
QListWidget::item {{ padding: 4px 6px; border-radius: 6px; }}
QListWidget::item:hover {{ background: {BG3}; }}
QListWidget::item:disabled {{ color: {TEXT_FAINT}; }}
QTextBrowser a {{ color: {ACCENT}; }}
"""


def checkmark_css():
    """Checkmark for checked boxes and menu items (QSS can only load images from files)."""
    import os
    import tempfile

    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QPainter, QPainterPath, QPen, QPixmap

    path = os.path.join(tempfile.gettempdir(), "viautu_check.png")
    if not os.path.exists(path):
        pm = QPixmap(32, 32)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(qc("#06121a"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        tick = QPainterPath(QPointF(8, 16.5))
        tick.lineTo(QPointF(13.5, 22))
        tick.lineTo(QPointF(24, 10))
        p.drawPath(tick)
        p.end()
        pm.save(path)
    url = path.replace("\\", "/")
    return (f"\nQCheckBox::indicator:checked {{ image: url({url}); }}"
            f"\nQMenu::indicator:checked {{ image: url({url}); }}")
