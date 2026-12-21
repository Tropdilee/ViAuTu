"""Custom-painted widgets: switches, sliders, waveform, spectrum/EQ, meters."""

import math

import numpy as np
from PyQt6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, pyqtProperty,
                          pyqtSignal)
from PyQt6.QtGui import (QBrush, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                         QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QAbstractButton, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel,
                             QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import theme as T
from .dsp import chain_response_db, response_db, speech_reference_db
from .i18n import tr


# ------------------------------------------------------------------ building blocks

def label(text, name=None, wrap=False):
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def divider():
    d = QFrame()
    d.setObjectName("Divider")
    return d


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)


def paint_logo(p: QPainter, rect: QRectF):
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, T.qc(T.ACCENT))
    g.setColorAt(1, T.qc(T.ACCENT2))
    r = rect.width() * 0.26
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(rect, r, r)
    # Waveform bars, highest in the middle: a voice coming through clearly
    heights = [0.22, 0.42, 0.68, 0.9, 0.62, 0.38, 0.2]
    n = len(heights)
    bw = rect.width() * 0.075
    gap = (rect.width() * 0.7 - n * bw) / (n - 1)
    x = rect.left() + rect.width() * 0.15
    cy = rect.center().y()
    p.setBrush(T.qc("#06121a", 235))
    for h in heights:
        hh = rect.height() * 0.62 * h
        p.drawRoundedRect(QRectF(x, cy - hh / 2, bw, hh), bw / 2, bw / 2)
        x += bw + gap


def make_app_icon():
    icon = QIcon()
    for size in (16, 32, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        paint_logo(p, QRectF(0, 0, size, size))
        p.end()
        icon.addPixmap(pm)
    return icon


class Logo(QWidget):
    def __init__(self, size=36):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        paint_logo(p, QRectF(self.rect()))


class ToggleSwitch(QAbstractButton):
    """Animated on/off switch."""

    def __init__(self, checked=True, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 22)
        self._knob = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._knob)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def get_knob(self):
        return self._knob

    def set_knob(self, v):
        self._knob = v
        self.update()

    knob = pyqtProperty(float, get_knob, set_knob)

    def setCheckedSilent(self, on):
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._knob = 1.0 if on else 0.0
        self.update()

    def sizeHint(self):
        return QSize(38, 22)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        k = self._knob
        if self.isEnabled():
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, T.qc(T.ACCENT, int(255 * k)))
            g.setColorAt(1, T.qc(T.ACCENT2, int(255 * k)))
            p.setPen(QPen(T.qc(T.BORDER_HI, int(255 * (1 - k))), 1))
            p.setBrush(T.qc(T.BG4))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        else:
            p.setPen(QPen(T.qc(T.BORDER), 1))
            p.setBrush(T.qc(T.BG3))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.left() + 3 + k * (r.width() - d - 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc("#ffffff" if self.isEnabled() else T.TEXT_FAINT))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class ParamSlider(QWidget):
    """Label + slider + value field, optionally logarithmic (frequencies)."""

    valueChanged = pyqtSignal(float)

    def __init__(self, text, lo, hi, step=0.1, decimals=1, unit="", log=False, tip="", label_width=124):
        super().__init__()
        self.lo, self.hi, self.step, self.log = lo, hi, step, log
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(10)
        self.lbl = QLabel(text)
        self.lbl.setFixedWidth(label_width)
        self.lbl.setObjectName("Dim")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.spin = QDoubleSpinBox()
        self.spin.setObjectName("Value")
        self.spin.setRange(lo, hi)
        self.spin.setDecimals(decimals)
        self.spin.setSingleStep(step)
        self.spin.setSuffix(f" {unit}" if unit else "")
        self.spin.setFixedWidth(92)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.spin.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.spin.setKeyboardTracking(False)
        lay.addWidget(self.lbl)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        if tip:
            for w in (self.lbl, self.slider, self.spin):
                w.setToolTip(tip)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def _to_pos(self, v):
        if self.log:
            t = (math.log10(max(v, 1e-9)) - math.log10(self.lo)) / (math.log10(self.hi) - math.log10(self.lo))
        else:
            t = (v - self.lo) / (self.hi - self.lo)
        return int(round(min(max(t, 0), 1) * 1000))

    def _from_pos(self, pos):
        t = pos / 1000
        if self.log:
            v = 10 ** (math.log10(self.lo) + t * (math.log10(self.hi) - math.log10(self.lo)))
        else:
            v = self.lo + t * (self.hi - self.lo)
        return round(v / self.step) * self.step

    def _from_slider(self, pos):
        v = self._from_pos(pos)
        self.spin.blockSignals(True)
        self.spin.setValue(v)
        self.spin.blockSignals(False)
        self.valueChanged.emit(self.spin.value())

    def _from_spin(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_pos(v))
        self.slider.blockSignals(False)
        self.valueChanged.emit(v)

    def value(self):
        return self.spin.value()

    def setValue(self, v):
        for w in (self.spin, self.slider):
            w.blockSignals(True)
        self.spin.setValue(v)
        self.slider.setValue(self._to_pos(v))
        for w in (self.spin, self.slider):
            w.blockSignals(False)


class ModuleCard(QFrame):
    """Collapsible module card with an on/off switch, like a plug-in in an effects chain."""

    toggled = pyqtSignal(bool)

    def __init__(self, title, hint="", switchable=True, number=None):
        super().__init__()
        self.setObjectName("Module")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.chevron = QPushButton("▾")
        self.chevron.setProperty("variant", "ghost")
        self.chevron.setFixedSize(24, 24)
        self.chevron.setStyleSheet("padding: 0px; font-size: 10pt;")
        self.chevron.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chevron.clicked.connect(self.toggle_collapsed)
        head.addWidget(self.chevron)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        t = label(f"{number:02d}  {title}" if number else title, "H3")
        titles.addWidget(t)
        self.hint = label(hint, "Faint")
        self.hint.setVisible(bool(hint))
        titles.addWidget(self.hint)
        head.addLayout(titles, 1)
        self.switch = ToggleSwitch(True) if switchable else None
        if self.switch:
            self.switch.toggled.connect(self._on_toggle)
            head.addWidget(self.switch)
        outer.addLayout(head)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(2, 4, 0, 0)
        self.body_layout.setSpacing(4)
        outer.addWidget(self.body)

    def add(self, w):
        self.body_layout.addWidget(w)
        return w

    def toggle_collapsed(self):
        vis = not self.body.isVisible()
        self.body.setVisible(vis)
        self.chevron.setText("▾" if vis else "▸")

    def _on_toggle(self, on):
        self._apply_active(on)
        self.toggled.emit(on)

    def _apply_active(self, on):
        self.body.setEnabled(on)
        self.setProperty("active", "true" if on else "false")
        repolish(self)

    def set_active(self, on):
        if self.switch:
            self.switch.setCheckedSilent(on)
        self._apply_active(on)


class FindingItem(QFrame):
    ICONS = {"ok": "✓", "info": "i", "warn": "!", "bad": "✕"}

    def __init__(self, level, title, detail):
        super().__init__()
        self.setObjectName("Finding")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)
        dot = QLabel(self.ICONS.get(level, "i"))
        col = T.LEVEL_COLORS.get(level, T.INFO)
        dot.setFixedSize(24, 24)
        dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dot.setStyleSheet(f"background: {col}22; color: {col}; border: 1px solid {col}66;"
                          f"border-radius: 12px; font-weight: 800;")
        lay.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "H3", wrap=True))
        texts.addWidget(label(detail, "Dim", wrap=True))
        lay.addLayout(texts, 1)


class Chip(QFrame):
    def __init__(self, text=""):
        super().__init__()
        self.setObjectName("Chip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 3, 9, 3)
        self.lbl = label(text, "ChipText")
        lay.addWidget(self.lbl)

    def setText(self, t):
        self.lbl.setText(t)


# ------------------------------------------------------------------ meter tile

class MetricTile(QWidget):
    """Before/after meter with a scale bar."""

    def __init__(self, title, unit, lo, hi, good="higher", decimals=1, tip=""):
        super().__init__()
        self.title, self.unit, self.lo, self.hi, self.good, self.decimals = title, unit, lo, hi, good, decimals
        self.before = None
        self.after = None
        self.target = None
        self.setMinimumSize(150, 104)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if tip:
            self.setToolTip(tip)

    def set_values(self, before=None, after=None, target=None):
        self.before, self.after, self.target = before, after, target
        self.update()

    def _fmt(self, v):
        if v is None:
            return "—"
        return f"{v:.{self.decimals}f}"

    def _improved(self):
        if self.before is None or self.after is None:
            return None
        if self.good == "higher":
            return self.after - self.before
        if self.good == "lower":
            return self.before - self.after
        if self.target is not None:
            return abs(self.before - self.target) - abs(self.after - self.target)
        return None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(T.qc(T.BORDER), 1))
        p.setBrush(T.qc(T.BG2))
        p.drawRoundedRect(r, 12, 12)
        pad = 14
        f = QFont(self.font())
        f.setPointSizeF(7.6)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        p.setFont(f)
        p.setPen(T.qc(T.TEXT_DIM))
        p.drawText(QRectF(pad, 10, r.width() - 2 * pad, 16), Qt.AlignmentFlag.AlignLeft, self.title.upper())

        main = self.after if self.after is not None else self.before
        delta = self._improved()
        col = T.TEXT
        if delta is not None:
            col = T.OK if delta > 0.05 * max(1, abs(self.hi - self.lo) / 20) else (T.WARN if delta < -0.01 else T.TEXT)
        f2 = QFont(self.font())
        f2.setPointSizeF(19)
        f2.setBold(True)
        p.setFont(f2)
        p.setPen(T.qc(col))
        txt = self._fmt(main)
        p.drawText(QRectF(pad, 26, r.width(), 34), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
        tw = p.fontMetrics().horizontalAdvance(txt)
        f3 = QFont(self.font())
        f3.setPointSizeF(8.5)
        p.setFont(f3)
        p.setPen(T.qc(T.TEXT_DIM))
        p.drawText(QRectF(pad + tw + 5, 34, 80, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.unit)
        if self.after is not None and self.before is not None:
            p.setPen(T.qc(T.TEXT_FAINT))
            p.drawText(QRectF(pad, 58, r.width() - 2 * pad, 16), Qt.AlignmentFlag.AlignLeft,
                       tr("was {v}").format(v=self._fmt(self.before)))
            if delta is not None and abs(delta) >= 10 ** -self.decimals:
                p.setPen(T.qc(T.OK if delta > 0 else T.WARN))
                arrow = "▲" if delta > 0 else "▼"
                p.drawText(QRectF(pad, 58, r.width() - 2 * pad, 16), Qt.AlignmentFlag.AlignRight,
                           f"{arrow} {abs(delta):.{self.decimals}f}")
        elif self.before is not None:
            p.setPen(T.qc(T.TEXT_FAINT))
            p.drawText(QRectF(pad, 58, r.width() - 2 * pad, 16), Qt.AlignmentFlag.AlignLeft, tr("bron"))

        # scale bar
        by = r.height() - 18
        bar = QRectF(pad, by, r.width() - 2 * pad, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.BG4))
        p.drawRoundedRect(bar, 2, 2)

        def xpos(v):
            t = (v - self.lo) / (self.hi - self.lo)
            return bar.left() + min(max(t, 0), 1) * bar.width()

        if self.target is not None:
            p.setPen(QPen(T.qc(T.TEXT_DIM), 1.2))
            x = xpos(self.target)
            p.drawLine(QPointF(x, by - 4), QPointF(x, by + 8))
        if main is not None:
            g = QLinearGradient(bar.topLeft(), bar.topRight())
            g.setColorAt(0, T.qc(T.ACCENT))
            g.setColorAt(1, T.qc(T.ACCENT2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(QRectF(bar.left(), by, max(xpos(main) - bar.left(), 3), 4), 2, 2)
        if self.before is not None and self.after is not None:
            p.setPen(QPen(T.qc(T.TEXT_DIM), 1.5))
            p.setBrush(T.qc(T.BG2))
            p.drawEllipse(QPointF(xpos(self.before), by + 2), 4, 4)
        if main is not None:
            p.setPen(QPen(T.qc(T.BG2), 2))
            p.setBrush(T.qc("#ffffff"))
            p.drawEllipse(QPointF(xpos(main), by + 2), 5, 5)


# ------------------------------------------------------------------ waveform

class WaveformView(QWidget):
    """Overview of the whole recording: waveform, speech regions, preview window and playhead."""

    previewMoved = pyqtSignal(float)
    seekRequested = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.setMouseTracking(True)
        self.env = None
        self.duration = 0.0
        self.segments = []
        self.preview_start = 0.0
        self.preview_len = 15.0
        self.playhead = None
        self.hover_x = None
        self._drag = None
        self._cache = None
        self.display_gain_db = 0.0
        self.placeholder = tr("Open een video om de golfvorm te zien")

    def set_data(self, env_peak, duration, segments):
        self.env = env_peak
        self.duration = max(duration, 0.01)
        self.segments = segments or []
        self._cache = None
        if env_peak is not None and len(env_peak):
            ref = float(np.percentile(env_peak, 99.5)) or 1e-6
            self.display_gain_db = -20 * math.log10(max(ref, 1e-6))
        self.update()

    def clear(self):
        self.env = None
        self.segments = []
        self.playhead = None
        self._cache = None
        self.update()

    def set_preview(self, start, length):
        self.preview_start, self.preview_len = start, length
        self.update()

    def set_playhead(self, t):
        self.playhead = t
        self.update()

    def _plot(self):
        return QRectF(self.rect()).adjusted(8, 22, -8, -22)

    def _x(self, t):
        pr = self._plot()
        return pr.left() + t / self.duration * pr.width()

    def _t(self, x):
        pr = self._plot()
        return min(max((x - pr.left()) / pr.width() * self.duration, 0), self.duration)

    def _build(self):
        pr = self._plot()
        w = max(int(pr.width()), 2)
        env = self.env
        ref = 10 ** (-self.display_gain_db / 20)
        cols = np.array_split(env, w) if len(env) >= w else [env[int(i * len(env) / w): int(i * len(env) / w) + 1] for i in range(w)]
        peaks = np.array([float(np.max(c)) if len(c) else 0.0 for c in cols])
        amp = np.clip(peaks / ref, 0, 1.15) ** 0.85
        mid = pr.center().y()
        half = pr.height() / 2 * 0.86
        top = [QPointF(pr.left() + i * pr.width() / w, mid - a * half) for i, a in enumerate(amp)]
        bot = [QPointF(pt.x(), 2 * mid - pt.y()) for pt in reversed(top)]
        poly = QPolygonF(top + bot)
        path = QPainterPath()
        path.addPolygon(poly)
        self._cache = (pr, path)

    def resizeEvent(self, e):
        self._cache = None
        super().resizeEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pr = self._plot()
        if self.env is None or not len(self.env):
            p.setPen(QPen(T.qc(T.BORDER_HI), 1.2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(6, 6, -6, -6), 12, 12)
            p.setPen(T.qc(T.TEXT_DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)
            return
        if self._cache is None or self._cache[0] != pr:
            self._build()
        _, path = self._cache
        # speech regions
        for s, e in self.segments:
            x0, x1 = self._x(s), self._x(e)
            p.fillRect(QRectF(x0, pr.top(), max(x1 - x0, 1), pr.height()), T.qc(T.ACCENT, 14))
            p.fillRect(QRectF(x0, pr.bottom() + 3, max(x1 - x0, 1), 3), T.qc(T.ACCENT, 170))
        # centre line
        p.setPen(QPen(T.qc(T.BORDER_HI), 1))
        p.drawLine(QPointF(pr.left(), pr.center().y()), QPointF(pr.right(), pr.center().y()))
        # waveform
        g = QLinearGradient(QPointF(0, pr.top()), QPointF(0, pr.bottom()))
        g.setColorAt(0.0, T.qc(T.ACCENT2, 150))
        g.setColorAt(0.5, T.qc(T.ACCENT, 110))
        g.setColorAt(1.0, T.qc(T.ACCENT2, 150))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawPath(path)
        # preview window
        x0, x1 = self._x(self.preview_start), self._x(min(self.preview_start + self.preview_len, self.duration))
        win = QRectF(x0, pr.top() - 14, max(x1 - x0, 2), pr.height() + 14)
        p.save()
        p.setClipRect(win)
        g2 = QLinearGradient(QPointF(0, pr.top()), QPointF(0, pr.bottom()))
        g2.setColorAt(0.0, T.qc(T.ACCENT2, 255))
        g2.setColorAt(0.5, T.qc(T.ACCENT, 255))
        g2.setColorAt(1.0, T.qc(T.ACCENT2, 255))
        p.setBrush(QBrush(g2))
        p.drawPath(path)
        p.restore()
        p.setPen(QPen(T.qc(T.ACCENT, 200), 1.4))
        p.setBrush(T.qc("#ffffff", 9))
        p.drawRoundedRect(win, 6, 6)
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(T.qc(T.ACCENT))
        p.drawText(QRectF(x0 + 7, pr.top() - 14, 200, 14), Qt.AlignmentFlag.AlignVCenter,
                   tr("PREVIEW · {s} s").format(s=f"{self.preview_len:.0f}"))
        # playhead
        if self.playhead is not None:
            x = self._x(self.playhead)
            p.setPen(QPen(T.qc("#ffffff", 50), 6))
            p.drawLine(QPointF(x, pr.top() - 4), QPointF(x, pr.bottom() + 4))
            p.setPen(QPen(T.qc("#ffffff"), 1.6))
            p.drawLine(QPointF(x, pr.top() - 4), QPointF(x, pr.bottom() + 4))
        if self.hover_x is not None and self._drag is None:
            p.setPen(QPen(T.qc(T.TEXT_DIM, 120), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(self.hover_x, pr.top()), QPointF(self.hover_x, pr.bottom()))
        # time axis
        f.setBold(False)
        f.setPointSizeF(7.5)
        p.setFont(f)
        p.setPen(T.qc(T.TEXT_FAINT))
        step = next((s for s in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200)
                     if s / self.duration * pr.width() > 64), 1800)
        t = 0.0
        while t <= self.duration + 1e-6:
            x = min(max(self._x(t) - 30, 0), self.width() - 60)
            p.drawText(QRectF(x, pr.bottom() + 6, 60, 14), Qt.AlignmentFlag.AlignCenter,
                       f"{int(t // 60)}:{int(t % 60):02d}")
            t += step
        if self.display_gain_db > 3:
            # on the side opposite the preview window, so they do not overlap
            right = (x0 + x1) / 2 < pr.center().x()
            box = QRectF(pr.right() - 260, 3, 260, 14) if right else QRectF(pr.left(), 3, 260, 14)
            p.drawText(box, Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft,
                       tr("weergave versterkt +{db} dB").format(db=f"{self.display_gain_db:.0f}"))

    def mousePressEvent(self, e):
        if self.env is None or e.button() != Qt.MouseButton.LeftButton:
            return
        x = e.position().x()
        x0, x1 = self._x(self.preview_start), self._x(self.preview_start + self.preview_len)
        if x0 <= x <= x1:
            self._drag = self._t(x) - self.preview_start
        else:
            self._drag = self.preview_len / 2
            self._move_to(self._t(x))

    def _move_to(self, t_cursor):
        start = t_cursor - self._drag
        start = min(max(start, 0.0), max(self.duration - self.preview_len, 0.0))
        self.preview_start = start
        self.update()

    def mouseMoveEvent(self, e):
        self.hover_x = e.position().x()
        if self._drag is not None:
            self._move_to(self._t(self.hover_x))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self.env is not None:
            x0, x1 = self._x(self.preview_start), self._x(self.preview_start + self.preview_len)
            inside = x0 <= self.hover_x <= x1
            self.setCursor(Qt.CursorShape.OpenHandCursor if inside else Qt.CursorShape.PointingHandCursor)
            if self.duration:
                self.setToolTip(f"{int(self._t(self.hover_x) // 60)}:{self._t(self.hover_x) % 60:04.1f}")
        self.update()

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.previewMoved.emit(self.preview_start)

    def leaveEvent(self, e):
        self.hover_x = None
        self.update()


# ------------------------------------------------------------------ spectrum + EQ

BAND_LIMITS = [(40, 600), (120, 1500), (700, 8000), (2000, 16000)]

# Layers of the spectrum view: key -> (colour, line style, label, explanation). Labels and explanations
# are Dutch source texts, translated with tr() where they are shown.
SPECTRUM_LAYERS = {
    "source": (T.ACCENT, "solid", "Spraak (bron)",
               "Gemiddeld frequentiespectrum van de spraakdelen in het origineel (pauzes niet meegeteld). "
               "Linker as, in dB t.o.v. de hoogste piek."),
    "processed": (T.ACCENT2, "solid", "Na bewerking (voorspeld)",
                  "Het bronspectrum plus de EQ- en filtercurve: zo verandert de klankkleur. Compressie en "
                  "ruisonderdrukking zitten hier niet in."),
    "measured": ("#f472b6", "dot", "Na bewerking (gemeten)",
                 "Echt gemeten op het bewerkte previewfragment, inclusief alle stappen van de keten. "
                 "Verschijnt nadat de preview is gerenderd."),
    "eq": ("#ffffff", "solid", "EQ-curve",
           "Totale versterking of demping per frequentie van laagafsnijding, hoogafsnijding en de vier "
           "EQ-banden. Rechter as, in dB (0 = onveranderd)."),
    "bands": ("#94a3b8", "solid", "Banden apart",
              "De curve van elke EQ-band afzonderlijk, in de kleur van zijn knooppunt."),
    "reference": (T.TEXT_DIM, "dash", "Referentie spraak",
                  "Standaard spraakspectrum (ANSI S3.5) op hetzelfde niveau gezet. Waar de bron eronder zakt "
                  "(vaak 1-4 kHz, de medeklinkers) klinkt spraak dof."),
    "noise": (T.TEXT_FAINT, "solid", "Ruis",
              "Spectrum van de achtergrond in de pauzes. Waar ruis dicht bij de spraak komt, helpt een "
              "EQ-boost niet: die versterkt de ruis net zo hard."),
    "outband": (T.WARN, "dash", "Geen signaal",
                "Gearceerd gebied boven de bandbreedte van de bron: daar zit niets om te versterken."),
}
DEFAULT_LAYERS = {"source": True, "processed": True, "measured": True, "eq": True, "bands": False,
                  "reference": True, "noise": True, "outband": True}

_TICKS_MAJOR = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
_TICKS_MINOR = [30, 40, 60, 80, 150, 300, 400, 600, 800, 1500, 3000, 4000, 6000, 8000, 15000]


def _fmt_freq(f):
    if f >= 1000:
        v = f / 1000
        return f"{v:.0f} kHz" if v >= 10 or abs(v - round(v)) < 0.05 else f"{v:.1f} kHz"
    return f"{f:.0f} Hz"


class SpectrumEqView(QWidget):
    """Speech spectrum with an interactive EQ curve (draggable nodes), switchable layers and zoom."""

    edited = pyqtSignal()
    editFinished = pyqtSignal()
    viewChanged = pyqtSignal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(250)
        self.setMouseTracking(True)
        self.settings = None
        self.freqs = None
        self.speech_db = None
        self.noise_db = None
        self.measured = None             # (freqs, db) of the processed preview
        self.bandwidth = None
        self.fmax = 20000.0
        self.view_lo, self.view_hi = 20.0, 20000.0
        self.layers = dict(DEFAULT_LAYERS)
        self.hover = None
        self.drag = None
        self.pan_from = None
        self.cursor_x = None
        self.eq_range = 18.0

    # --- data and view
    def set_settings(self, s):
        self.settings = s
        self.fmax = min(20000.0, s.sample_rate / 2 * 0.98)
        self.view_hi = min(self.view_hi, self.fmax)
        self.update()

    def set_analysis(self, a):
        if a is None:
            self.freqs = self.speech_db = self.noise_db = None
            self.bandwidth = None
        else:
            self.freqs, self.speech_db, self.noise_db = a.spec_freqs, a.speech_psd_db, a.noise_psd_db
            self.bandwidth = a.bandwidth_hz
        self.measured = None
        self.update()

    def set_measured(self, a):
        self.measured = (a.spec_freqs, a.speech_psd_db) if a is not None and a.speech_psd_db is not None else None
        self.update()

    def set_layer(self, key, on):
        self.layers[key] = bool(on)
        self.update()

    def set_eq_range(self, db):
        self.eq_range = float(db)
        self.update()

    def set_view(self, lo, hi):
        lo = max(20.0, min(lo, self.fmax / 1.5))
        hi = min(self.fmax, max(hi, lo * 1.5))
        self.view_lo, self.view_hi = lo, hi
        self.viewChanged.emit(lo, hi)
        self.update()

    def reset_view(self):
        self.set_view(20.0, self.fmax)

    def zoom(self, factor, center=None):
        """factor < 1 zooms in. center: frequency that stays in place (default: the middle)."""
        llo, lhi = math.log10(self.view_lo), math.log10(self.view_hi)
        c = math.log10(center) if center else (llo + lhi) / 2
        new_lo, new_hi = c - (c - llo) * factor, c + (lhi - c) * factor
        width = new_hi - new_lo
        if width < math.log10(1.5):                       # at most ~1.5x frequency range in view
            return
        lo, hi = 10 ** new_lo, 10 ** new_hi
        if lo < 20:
            hi, lo = hi * 20 / lo, 20.0
        if hi > self.fmax:
            lo, hi = lo * self.fmax / hi, self.fmax
        self.set_view(lo, hi)

    def zoomed(self):
        return self.view_lo > 21 or self.view_hi < self.fmax * 0.99

    # --- coordinates
    def _plot(self):
        return QRectF(self.rect()).adjusted(44, 14, -46, -24)

    def _fx(self, f):
        pr = self._plot()
        t = (math.log10(max(f, 1)) - math.log10(self.view_lo)) / (math.log10(self.view_hi) - math.log10(self.view_lo))
        return pr.left() + t * pr.width()

    def _xf(self, x):
        pr = self._plot()
        t = (x - pr.left()) / pr.width()
        return 10 ** (math.log10(self.view_lo) + t * (math.log10(self.view_hi) - math.log10(self.view_lo)))

    def _gy(self, g):
        pr = self._plot()
        return pr.center().y() - g / self.eq_range * pr.height() / 2

    def _yg(self, y):
        pr = self._plot()
        return (pr.center().y() - y) / (pr.height() / 2) * self.eq_range

    def _sy(self, db):        # spectrum axis: 0 dB at the top, -72 at the bottom
        pr = self._plot()
        return pr.top() + (-db) / 72.0 * pr.height()

    def _grid_freqs(self, n=420):
        return np.logspace(math.log10(self.view_lo), math.log10(self.view_hi), n)

    def _nodes(self):
        s = self.settings
        if s is None:
            return []
        nodes = []
        if s.highpass_enabled:
            hp_resp = response_db("highpass", s.highpass_hz, s.sample_rate, [s.highpass_hz])[0]
            hp_resp *= 2 if s.highpass_steep else 1
            nodes.append(("hp", s.highpass_hz, hp_resp, T.HP_COLOR, True))
        for i, b in enumerate(s.eq_bands):
            nodes.append((i, b.freq, b.gain, T.BAND_COLORS[i], b.enabled and s.eq_enabled))
        return [n for n in nodes if self.view_lo <= n[1] <= self.view_hi]

    def _node_pos(self, n):
        return QPointF(self._fx(n[1]), self._gy(max(min(n[2], self.eq_range), -self.eq_range)))

    def _hit(self, pos):
        if not self.layers.get("eq", True):
            return None
        best, bd = None, 14.0
        for n in self._nodes():
            d = math.hypot(self._node_pos(n).x() - pos.x(), self._node_pos(n).y() - pos.y())
            if d < bd:
                best, bd = n[0], d
        return best

    def _spectrum_offset(self, freqs, db):
        sel = (freqs > 80) & (freqs <= self.fmax)
        return -6 - np.nanmax(db[sel]) if np.any(sel) else 0.0

    # --- painting
    def _curve_path(self, freqs, values, ymap):
        path = QPainterPath()
        first = True
        for f, v in zip(freqs, values):
            if not np.isfinite(v) or f > self.fmax:
                continue
            pt = QPointF(self._fx(f), ymap(v))
            if first:
                path.moveTo(pt)
                first = False
            else:
                path.lineTo(pt)
        return path

    def _fill_path(self, line, bottom_y):
        path = QPainterPath(line)
        if line.elementCount() == 0:
            return path
        last = line.elementAt(line.elementCount() - 1)
        first = line.elementAt(0)
        path.lineTo(last.x, bottom_y)
        path.lineTo(first.x, bottom_y)
        path.closeSubpath()
        return path

    def _draw_grid(self, p, pr):
        used = []
        for f in _TICKS_MAJOR + _TICKS_MINOR:
            if not (self.view_lo * 0.999 <= f <= self.view_hi * 1.001):
                continue
            x = self._fx(f)
            if any(abs(x - u) < 44 for u in used):
                continue
            used.append(x)
            p.setPen(QPen(T.qc(T.BORDER if f in _TICKS_MAJOR else T.BG3), 1))
            p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
            p.setPen(T.qc(T.TEXT_FAINT))
            txt = (f"{f / 1000:g}k" if f >= 1000 else str(f))
            p.drawText(QRectF(x - 22, pr.bottom() + 5, 44, 14), Qt.AlignmentFlag.AlignCenter, txt)
        step = 6 if self.eq_range <= 12 else 12 if self.eq_range <= 18 else 12
        g = -int(self.eq_range // step) * step
        while g <= self.eq_range:
            y = self._gy(g)
            p.setPen(QPen(T.qc(T.BORDER_HI if g == 0 else T.BORDER), 1))
            p.drawLine(QPointF(pr.left(), y), QPointF(pr.right(), y))
            p.setPen(T.qc(T.TEXT_FAINT))
            p.drawText(QRectF(pr.right() + 6, y - 7, 40, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{g:+d}" if g else "0 dB")
            g += step
        for db in (-12, -24, -36, -48, -60):
            y = self._sy(db)
            p.drawText(QRectF(0, y - 7, pr.left() - 6, 14), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db}")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pr = self._plot()
        small = QFont(self.font())
        small.setPointSizeF(7.5)
        p.setFont(small)
        self._draw_grid(p, pr)
        L = self.layers
        s = self.settings

        if L["outband"] and self.bandwidth and self.bandwidth < self.fmax * 0.9 and self.bandwidth < self.view_hi:
            x = max(self._fx(self.bandwidth), pr.left())
            area = QRectF(x, pr.top(), pr.right() - x, pr.height())
            p.fillRect(area, T.qc(T.BG0, 150))
            p.fillRect(area, QBrush(T.qc(T.BORDER_HI, 90), Qt.BrushStyle.BDiagPattern))
            p.setPen(QPen(T.qc(T.WARN, 140), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
            p.setPen(T.qc(T.WARN, 200))
            p.drawText(QRectF(x + 8, pr.top() + 6, max(area.width() - 12, 60), 30),
                       int(Qt.AlignmentFlag.AlignLeft.value | Qt.TextFlag.TextWordWrap.value),
                       tr("geen signaal in bron boven {k} kHz").format(k=f"{self.bandwidth / 1000:.1f}"))

        p.save()
        p.setClipRect(pr.adjusted(-1, -1, 1, 1))
        sp = None
        if self.speech_db is not None:
            freqs = self.freqs
            offset = self._spectrum_offset(freqs, self.speech_db)
            sp = self.speech_db + offset
            if L["noise"] and self.noise_db is not None:
                line = self._curve_path(freqs, self.noise_db + offset, self._sy)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(T.qc(T.TEXT_FAINT, 40))
                p.drawPath(self._fill_path(line, pr.bottom()))
                p.setPen(QPen(T.qc(T.TEXT_FAINT, 140), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(line)
            if L["reference"]:
                ref = speech_reference_db(freqs)
                core = (freqs > 250) & (freqs < 2500)
                if np.any(core):
                    ref = ref + np.nanmean(sp[core]) - np.mean(ref[core])
                    rsel = (freqs >= 100) & (freqs <= 8000)
                    p.setPen(QPen(T.qc(T.TEXT_DIM, 150), 1.2, Qt.PenStyle.DashLine))
                    p.drawPath(self._curve_path(freqs[rsel], ref[rsel], self._sy))
            if L["source"]:
                line = self._curve_path(freqs, sp, self._sy)
                g = QLinearGradient(QPointF(0, pr.top()), QPointF(0, pr.bottom()))
                g.setColorAt(0, T.qc(T.ACCENT, 80))
                g.setColorAt(1, T.qc(T.ACCENT, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(g))
                p.drawPath(self._fill_path(line, pr.bottom()))
                p.setPen(QPen(T.qc(T.ACCENT, 170), 1.3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(line)
            if L["processed"] and s is not None:
                path = self._curve_path(freqs, sp + chain_response_db(s, freqs, s.sample_rate), self._sy)
                p.setPen(QPen(T.qc(T.ACCENT2, 50), 6))
                p.drawPath(path)
                p.setPen(QPen(T.qc(T.ACCENT2, 235), 1.8))
                p.drawPath(path)
        if L["measured"] and self.measured is not None:
            mf, mdb = self.measured
            path = self._curve_path(mf, mdb + self._spectrum_offset(mf, mdb), self._sy)
            p.setPen(QPen(T.qc(SPECTRUM_LAYERS["measured"][0], 220), 1.6, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        if s is not None and (L["eq"] or L["bands"]):
            grid = self._grid_freqs()
            if L["bands"]:
                for i, b in enumerate(s.eq_bands):
                    if b.enabled and s.eq_enabled and abs(b.gain) >= 0.05:
                        br = response_db(b.kind, b.freq, s.sample_rate, grid, b.gain, b.q)
                        p.setPen(QPen(T.qc(T.BAND_COLORS[i], 170), 1.3))
                        p.drawPath(self._curve_path(grid, br, self._gy))
            if L["eq"]:
                resp = np.clip(chain_response_db(s, grid, s.sample_rate), -self.eq_range * 1.2, self.eq_range * 1.2)
                line = self._curve_path(grid, resp, self._gy)
                fill = QPainterPath(line)
                fill.lineTo(self._fx(grid[-1]), self._gy(0))
                fill.lineTo(self._fx(grid[0]), self._gy(0))
                fill.closeSubpath()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(T.qc("#ffffff", 16))
                p.drawPath(fill)
                active = self.drag if self.drag is not None else self.hover
                if isinstance(active, int) and not L["bands"]:
                    b = s.eq_bands[active]
                    br = response_db(b.kind, b.freq, s.sample_rate, grid, b.gain, b.q)
                    p.setPen(QPen(T.qc(T.BAND_COLORS[active], 150), 1.2))
                    p.drawPath(self._curve_path(grid, br, self._gy))
                p.setPen(QPen(T.qc("#ffffff", 40), 5))
                p.drawPath(line)
                p.setPen(QPen(T.qc("#ffffff", 230), 1.8))
                p.drawPath(line)

        # readout at the cursor
        if self.cursor_x is not None and self.hover is None and self.drag is None and pr.left() <= self.cursor_x <= pr.right():
            x = self.cursor_x
            p.setPen(QPen(T.qc(T.TEXT_DIM, 110), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(x, pr.top()), QPointF(x, pr.bottom()))
        p.restore()

        if s is not None and L["eq"]:
            for n in self._nodes():
                key, f, g, col, on = n
                pt = self._node_pos(n)
                hot = key == self.hover or key == self.drag
                rad = 8.5 if hot else 7
                if hot:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(T.qc(col, 60))
                    p.drawEllipse(pt, rad + 6, rad + 6)
                p.setPen(QPen(T.qc(T.BG0), 2))
                p.setBrush(T.qc(col) if on else T.qc(T.BG2))
                if not on:
                    p.setPen(QPen(T.qc(col, 200), 2))
                p.drawEllipse(pt, rad, rad)
                f2 = QFont(self.font())
                f2.setPointSizeF(7)
                f2.setBold(True)
                p.setFont(f2)
                p.setPen(T.qc("#06121a") if on else T.qc(col))
                p.drawText(QRectF(pt.x() - rad, pt.y() - rad, 2 * rad, 2 * rad), Qt.AlignmentFlag.AlignCenter,
                           "H" if key == "hp" else str(key + 1))
            info = self.drag if self.drag is not None else self.hover
            if info is not None:
                self._draw_tooltip(p, info)
        if self.cursor_x is not None and self.hover is None and self.drag is None:
            self._draw_readout(p, pr, sp)
        if self.zoomed():
            p.setFont(small)
            p.setPen(T.qc(T.ACCENT))
            p.drawText(QRectF(pr.left() + 6, pr.top() + 4, 300, 14), Qt.AlignmentFlag.AlignLeft,
                       tr("ingezoomd: {lo} – {hi} · dubbelklik = alles").format(
                           lo=_fmt_freq(self.view_lo), hi=_fmt_freq(self.view_hi)))

    def _draw_readout(self, p, pr, sp):
        x = self.cursor_x
        if not (pr.left() <= x <= pr.right()):
            return
        f = self._xf(x)
        parts = [_fmt_freq(f)]
        s = self.settings
        if s is not None:
            parts.append(tr("EQ {g} dB").format(g=f"{chain_response_db(s, [f], s.sample_rate)[0]:+.1f}"))
        if sp is not None:
            v = float(np.interp(math.log10(f), np.log10(self.freqs), sp))
            parts.append(tr("spraak {v} dB").format(v=f"{v:.0f}"))
        txt = "  ·  ".join(parts)
        font = QFont(self.font())
        font.setPointSizeF(8)
        p.setFont(font)
        w = p.fontMetrics().horizontalAdvance(txt) + 16
        r = QRectF(min(max(x + 10, pr.left()), pr.right() - w), pr.bottom() - 26, w, 20)
        p.setPen(QPen(T.qc(T.BORDER_HI), 1))
        p.setBrush(T.qc(T.BG3, 235))
        p.drawRoundedRect(r, 6, 6)
        p.setPen(T.qc(T.TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, txt)

    def _draw_tooltip(self, p, key):
        s = self.settings
        if key == "hp":
            txt = f"{tr('Laagafsnijding')}  {s.highpass_hz:.0f} Hz  {'24' if s.highpass_steep else '12'} dB/oct"
            pt = QPointF(self._fx(s.highpass_hz), self._gy(-3))
            col = T.HP_COLOR
        else:
            b = s.eq_bands[key]
            txt = f"{tr(b.name)}  {_fmt_freq(b.freq)}  {b.gain:+.1f} dB  Q {b.q:.2f}"
            pt = QPointF(self._fx(b.freq), self._gy(max(min(b.gain, self.eq_range), -self.eq_range)))
            col = T.BAND_COLORS[key]
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        f.setBold(True)
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(txt) + 18
        r = QRectF(pt.x() - w / 2, pt.y() - 40, w, 24)
        pr = self._plot()
        if r.left() < pr.left():
            r.moveLeft(pr.left())
        if r.right() > pr.right():
            r.moveRight(pr.right())
        if r.top() < 2:
            r.moveTop(pt.y() + 16)
        p.setPen(QPen(T.qc(col, 180), 1))
        p.setBrush(T.qc(T.BG3, 240))
        p.drawRoundedRect(r, 7, 7)
        p.setPen(T.qc(T.TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, txt)

    # --- interaction
    def mouseMoveEvent(self, e):
        pos = e.position()
        s = self.settings
        self.cursor_x = pos.x()
        if self.drag is not None and s is not None:
            f = self._xf(pos.x())
            if self.drag == "hp":
                s.highpass_hz = round(min(max(f, 20), 400))
            else:
                b = s.eq_bands[self.drag]
                lo, hi = BAND_LIMITS[self.drag]
                b.freq = round(min(max(f, lo), min(hi, s.sample_rate / 2 * 0.9)), 0 if f < 1000 else -1)
                b.gain = round(min(max(self._yg(pos.y()), -self.eq_range), self.eq_range) * 2) / 2
                if not b.enabled:
                    b.enabled = True
            self.edited.emit()
            self.update()
            return
        if self.pan_from is not None:
            x0, lo, hi = self.pan_from
            pr = self._plot()
            shift = (pos.x() - x0) / pr.width() * (math.log10(hi) - math.log10(lo))
            new_lo, new_hi = 10 ** (math.log10(lo) - shift), 10 ** (math.log10(hi) - shift)
            if new_lo >= 20 and new_hi <= self.fmax:
                self.set_view(new_lo, new_hi)
            return
        h = self._hit(pos)
        if h != self.hover:
            self.hover = h
        self.setCursor(Qt.CursorShape.SizeAllCursor if h is not None else
                       (Qt.CursorShape.OpenHandCursor if self.zoomed() else Qt.CursorShape.CrossCursor))
        self.update()

    def mousePressEvent(self, e):
        h = self._hit(e.position())
        if h is None or self.settings is None:
            if e.button() == Qt.MouseButton.LeftButton and self.zoomed():
                self.pan_from = (e.position().x(), self.view_lo, self.view_hi)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = h
        elif e.button() == Qt.MouseButton.RightButton:
            if h == "hp":
                self.settings.highpass_steep = not self.settings.highpass_steep
            else:
                b = self.settings.eq_bands[h]
                b.enabled = not b.enabled
            self.edited.emit()
            self.editFinished.emit()
            self.update()

    def mouseReleaseEvent(self, e):
        self.pan_from = None
        if self.drag is not None:
            self.drag = None
            self.editFinished.emit()
            self.update()

    def mouseDoubleClickEvent(self, e):
        h = self._hit(e.position())
        if isinstance(h, int) and self.settings is not None:
            self.settings.eq_bands[h].gain = 0.0
            self.edited.emit()
            self.editFinished.emit()
            self.update()
        elif h is None:
            self.reset_view()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        h = self._hit(e.position())
        if isinstance(h, int) and self.settings is not None:
            b = self.settings.eq_bands[h]
            b.q = round(min(max(b.q * (1.12 ** steps), 0.3), 6.0), 2)
            self.edited.emit()
            self.editFinished.emit()
        elif steps:
            self.zoom(0.8 ** steps, self._xf(e.position().x()))
        self.update()
        e.accept()

    def leaveEvent(self, e):
        self.cursor_x = None
        if self.drag is None:
            self.hover = None
        self.update()


class LegendToggle(QAbstractButton):
    """Legend entry that doubles as an on/off switch for its layer: line sample + label."""

    def __init__(self, colour, style, text, tip):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.colour, self.style, self.label = colour, style, text
        self.setToolTip(tip)
        self.toggled.connect(lambda _: self.update())

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.label) + 46, 26)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        p.setPen(QPen(T.qc(T.BORDER_HI if on else T.BORDER), 1))
        p.setBrush(T.qc(T.BG3 if on else T.BG1))
        p.drawRoundedRect(r, 12, 12)
        styles = {"solid": Qt.PenStyle.SolidLine, "dash": Qt.PenStyle.DashLine, "dot": Qt.PenStyle.DotLine}
        p.setPen(QPen(T.qc(self.colour, 255 if on else 70), 2.2, styles[self.style]))
        y = r.center().y()
        p.drawLine(QPointF(r.left() + 10, y), QPointF(r.left() + 26, y))
        p.setPen(T.qc(T.TEXT if on else T.TEXT_FAINT))
        f = QFont(self.font())
        f.setStrikeOut(not on)
        p.setFont(f)
        p.drawText(r.adjusted(32, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.label)


# ------------------------------------------------------------------ video timeline

class TimelineView(QWidget):
    """Video editing timeline: thumbnails, waveform, speech, removed ranges, selection and playhead."""

    seek = pyqtSignal(float)
    selectionChanged = pyqtSignal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(178)
        self.setMouseTracking(True)
        self.duration = 0.0
        self.env = None
        self.segments = []
        self.cuts = []
        self.thumbs = None              # QPixmap strip covering the whole video
        self.playhead = 0.0
        self.sel = None                 # (start, end) or None
        self.view = (0.0, 0.0)
        self._press = None
        self.hover_t = None

    def set_media(self, duration, env, segments):
        self.duration = max(duration, 0.01)
        self.env, self.segments = env, segments or []
        self.view = (0.0, self.duration)
        self.update()

    def set_thumbs(self, pixmap):
        self.thumbs = pixmap
        self.update()

    def set_cuts(self, cuts):
        self.cuts = list(cuts)
        self.update()

    def set_playhead(self, t):
        self.playhead = t
        self.update()

    def set_selection(self, sel):
        self.sel = sel
        self.update()

    def zoom(self, factor, center=None):
        a, b = self.view
        c = center if center is not None else (a + b) / 2
        width = min(max((b - a) * factor, 1.0), self.duration)
        a = min(max(c - (c - a) * width / (b - a), 0.0), self.duration - width)
        self.view = (a, a + width)
        self.update()

    def reset_zoom(self):
        self.view = (0.0, self.duration)
        self.update()

    def _area(self):
        return QRectF(self.rect()).adjusted(8, 18, -8, -20)

    def _x(self, t):
        r = self._area()
        a, b = self.view
        return r.left() + (t - a) / max(b - a, 1e-6) * r.width()

    def _t(self, x):
        r = self._area()
        a, b = self.view
        return min(max(a + (x - r.left()) / r.width() * (b - a), 0.0), self.duration)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._area()
        if not self.duration or self.env is None:
            p.setPen(QPen(T.qc(T.BORDER_HI), 1.2, Qt.PenStyle.DashLine))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(6, 6, -6, -6), 12, 12)
            p.setPen(T.qc(T.TEXT_DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Open een video om te knippen"))
            return
        thumb_h = r.height() * 0.52
        tr_rect = QRectF(r.left(), r.top(), r.width(), thumb_h)
        wv_rect = QRectF(r.left(), r.top() + thumb_h + 6, r.width(), r.height() - thumb_h - 6)
        p.save()
        p.setClipRect(r)
        # thumbnails: the strip covers 0..duration, drawn for the visible part
        p.fillRect(tr_rect, T.qc(T.BG0))
        if self.thumbs is not None and not self.thumbs.isNull():
            a, b = self.view
            sx = a / self.duration * self.thumbs.width()
            sw = (b - a) / self.duration * self.thumbs.width()
            p.drawPixmap(tr_rect, self.thumbs, QRectF(sx, 0, sw, self.thumbs.height()))
        # waveform
        p.fillRect(wv_rect, T.qc(T.BG1))
        for s0, e0 in self.segments:
            x0, x1 = self._x(s0), self._x(e0)
            p.fillRect(QRectF(x0, wv_rect.top(), max(x1 - x0, 1), wv_rect.height()), T.qc(T.ACCENT, 18))
        env = self.env
        if len(env):
            ref = float(np.percentile(env, 99.5)) or 1e-6
            w = int(wv_rect.width())
            mid, half = wv_rect.center().y(), wv_rect.height() / 2 * 0.9
            p.setPen(QPen(T.qc(T.ACCENT, 190), 1))
            for i in range(w):
                t0, t1 = self._t(wv_rect.left() + i), self._t(wv_rect.left() + i + 1)
                i0, i1 = int(t0 / 0.01), max(int(t1 / 0.01), int(t0 / 0.01) + 1)
                if i0 >= len(env):
                    break
                amp = min(float(np.max(env[i0:i1])) / ref, 1.0) ** 0.8 * half
                x = wv_rect.left() + i
                p.drawLine(QPointF(x, mid - amp), QPointF(x, mid + amp))
        # removed ranges
        for a, b in self.cuts:
            x0, x1 = self._x(a), self._x(b)
            box = QRectF(x0, r.top(), max(x1 - x0, 1), r.height())
            p.fillRect(box, T.qc(T.BG0, 190))
            p.fillRect(box, QBrush(T.qc(T.BAD, 120), Qt.BrushStyle.BDiagPattern))
            p.setPen(QPen(T.qc(T.BAD, 200), 1.2))
            p.drawLine(QPointF(x0, r.top()), QPointF(x0, r.bottom()))
            p.drawLine(QPointF(x1, r.top()), QPointF(x1, r.bottom()))
        # selection
        if self.sel:
            x0, x1 = self._x(min(self.sel)), self._x(max(self.sel))
            p.setPen(QPen(T.qc(T.INFO), 1.5))
            p.setBrush(T.qc(T.INFO, 40))
            p.drawRect(QRectF(x0, r.top(), max(x1 - x0, 1), r.height()))
        p.restore()
        # time axis
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        p.setFont(f)
        p.setPen(T.qc(T.TEXT_FAINT))
        a, b = self.view
        span = b - a
        step = next((s for s in (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s / span * r.width() > 70), 1200)
        t = math.ceil(a / step) * step
        while t <= b + 1e-6:
            x = self._x(t)
            label = f"{int(t // 60)}:{t % 60:04.1f}" if step < 1 else f"{int(t // 60)}:{int(t % 60):02d}"
            p.drawText(QRectF(x - 30, r.bottom() + 4, 60, 14), Qt.AlignmentFlag.AlignCenter, label)
            t += step
        if self.sel:
            p.setPen(T.qc(T.INFO))
            d = abs(self.sel[1] - self.sel[0])
            p.drawText(QRectF(r.left(), 1, r.width(), 15), Qt.AlignmentFlag.AlignLeft,
                       tr("selectie {a} – {b} ({d} s)").format(a=_fmt_time(min(self.sel)), b=_fmt_time(max(self.sel)),
                                                               d=f"{d:.2f}"))
        if span < self.duration * 0.99:
            p.setPen(T.qc(T.ACCENT))
            p.drawText(QRectF(r.left(), 1, r.width(), 15), Qt.AlignmentFlag.AlignRight,
                       tr("ingezoomd · dubbelklik = alles"))
        # playhead
        x = self._x(self.playhead)
        if r.left() - 1 <= x <= r.right() + 1:
            p.setPen(QPen(T.qc("#ffffff", 60), 6))
            p.drawLine(QPointF(x, r.top() - 4), QPointF(x, r.bottom() + 4))
            p.setPen(QPen(T.qc("#ffffff"), 1.6))
            p.drawLine(QPointF(x, r.top() - 4), QPointF(x, r.bottom() + 4))
            p.setBrush(T.qc("#ffffff"))
            p.drawPolygon(QPolygonF([QPointF(x - 5, r.top() - 10), QPointF(x + 5, r.top() - 10), QPointF(x, r.top() - 3)]))

    def mousePressEvent(self, e):
        if not self.duration or e.button() != Qt.MouseButton.LeftButton:
            return
        t = self._t(e.position().x())
        self._press = (t, e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self._press[1] and self.sel:
            self.sel = (min(self.sel), t) if abs(t - min(self.sel)) > abs(t - max(self.sel)) else (max(self.sel), t)
        else:
            self.sel = None
            self.playhead = t
            self.seek.emit(t)
        self.update()

    def mouseMoveEvent(self, e):
        self.hover_t = self._t(e.position().x())
        if self._press is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            t0 = self._press[0] if not self._press[1] or not self.sel else self.sel[0]
            t = self.hover_t
            if abs(self._x(t) - self._x(t0)) > 3:
                self.sel = (t0, t)
        if self.duration:
            self.setToolTip(_fmt_time(self.hover_t))
        self.update()

    def mouseReleaseEvent(self, e):
        if self._press is not None and self.sel:
            a, b = min(self.sel), max(self.sel)
            self.sel = (a, b)
            self.selectionChanged.emit(a, b)
        self._press = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        self.reset_zoom()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if not self.duration or not steps:
            return
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            a, b = self.view
            shift = -(b - a) * 0.15 * steps
            shift = min(max(shift, -a), self.duration - b)
            self.view = (a + shift, b + shift)
            self.update()
        else:
            self.zoom(0.8 ** steps, self._t(e.position().x()))
        e.accept()


def _fmt_time(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


# ------------------------------------------------------------------ live level meter

class LevelMeter(QWidget):
    """Live input meter: RMS bar, peak bar, peak hold, clip light and a 20 s history (dBFS)."""

    FLOOR = -60.0

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.peak = self.rms = self.FLOOR
        self.hold, self.hold_time = self.FLOOR, 0.0
        self.clips = 0
        self.history = []          # peak per block, newest last
        self.max_history = 20 * 25
        self.setToolTip(tr("Klik om de clip-teller te wissen"))

    def push(self, peak, rms, clipped):
        import time
        decay = 1.2                                # dB per update: bars fall smoothly
        self.peak = peak if peak > self.peak else max(peak, self.peak - decay)
        self.rms = rms if rms > self.rms else max(rms, self.rms - decay)
        now = time.monotonic()
        if peak >= self.hold or now - self.hold_time > 1.5:
            self.hold, self.hold_time = peak, now
        if clipped:
            self.clips += 1
        self.history.append(peak)
        if len(self.history) > self.max_history:
            del self.history[: len(self.history) - self.max_history]
        self.update()

    def reset(self):
        self.peak = self.rms = self.hold = self.FLOOR
        self.clips = 0
        self.history.clear()
        self.update()

    def mousePressEvent(self, e):
        self.clips = 0
        self.update()

    def _x(self, db, r):
        t = (min(max(db, self.FLOOR), 0.0) - self.FLOOR) / -self.FLOOR
        return r.left() + t * r.width()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        p.setFont(f)
        full = QRectF(self.rect()).adjusted(4, 4, -64, -4)
        bar = QRectF(full.left(), full.top() + 6, full.width(), 30)
        # zones
        for lo, hi, col in ((self.FLOOR, -12, T.OK), (-12, -3, T.WARN), (-3, 0, T.BAD)):
            p.fillRect(QRectF(self._x(lo, bar), bar.top(), self._x(hi, bar) - self._x(lo, bar), bar.height()),
                       T.qc(col, 28))
        g = QLinearGradient(bar.topLeft(), bar.topRight())
        g.setColorAt(0.0, T.qc(T.OK))
        g.setColorAt(0.8, T.qc(T.OK))
        g.setColorAt(0.85, T.qc(T.WARN))
        g.setColorAt(0.95, T.qc(T.BAD))
        g.setColorAt(1.0, T.qc(T.BAD))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.setOpacity(0.55)
        p.drawRect(QRectF(bar.left(), bar.top(), self._x(self.peak, bar) - bar.left(), bar.height()))
        p.setOpacity(1.0)
        p.drawRect(QRectF(bar.left(), bar.top() + 6, self._x(self.rms, bar) - bar.left(), bar.height() - 12))
        x = self._x(self.hold, bar)
        p.setPen(QPen(T.qc("#ffffff"), 2))
        p.drawLine(QPointF(x, bar.top() - 3), QPointF(x, bar.bottom() + 3))
        p.setPen(QPen(T.qc(T.BORDER_HI), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(bar)
        # scale
        p.setPen(T.qc(T.TEXT_FAINT))
        for db in (-60, -48, -36, -24, -18, -12, -6, -3, 0):
            xx = self._x(db, bar)
            p.drawLine(QPointF(xx, bar.bottom() + 2), QPointF(xx, bar.bottom() + 6))
            p.drawText(QRectF(xx - 16, bar.bottom() + 6, 32, 12), Qt.AlignmentFlag.AlignCenter, str(db))
        # clip light
        led = QRectF(full.right() + 14, bar.top(), 46, bar.height())
        on = self.clips > 0
        p.setPen(QPen(T.qc(T.BAD if on else T.BORDER_HI), 1))
        p.setBrush(T.qc(T.BAD, 230 if on else 30))
        p.drawRoundedRect(led, 6, 6)
        p.setPen(T.qc("#ffffff" if on else T.TEXT_FAINT))
        f2 = QFont(self.font())
        f2.setPointSizeF(7.5)
        f2.setBold(True)
        p.setFont(f2)
        p.drawText(led, Qt.AlignmentFlag.AlignCenter, f"CLIP\n{self.clips}" if on else "CLIP")
        # history: last 20 s of peaks
        hist = QRectF(full.left(), bar.bottom() + 24, full.width() + 60, self.height() - bar.bottom() - 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.BG1))
        p.drawRoundedRect(hist, 6, 6)
        p.setPen(QPen(T.qc(T.WARN, 90), 1, Qt.PenStyle.DashLine))
        y12 = hist.bottom() - (1 - (-12 / self.FLOOR)) * hist.height()
        p.drawLine(QPointF(hist.left(), y12), QPointF(hist.right(), y12))
        if self.history:
            n = self.max_history
            step = hist.width() / n
            x0 = hist.right() - len(self.history) * step
            for i, v in enumerate(self.history):
                h = (min(max(v, self.FLOOR), 0) - self.FLOOR) / -self.FLOOR * hist.height()
                col = T.BAD if v > -3 else T.WARN if v > -12 else T.ACCENT
                p.fillRect(QRectF(x0 + i * step, hist.bottom() - h, max(step, 1), h), T.qc(col, 200))
        p.setFont(f)
        p.setPen(T.qc(T.TEXT_FAINT))
        p.drawText(hist.adjusted(6, 2, -6, -2), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                   tr("laatste 20 s · stippellijn = −12 dBFS"))
