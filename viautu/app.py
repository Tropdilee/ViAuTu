"""ViAuTu Studio - main window."""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QLocale, QObject, QSettings, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QActionGroup, QDesktopServices, QKeySequence
from PyQt6.QtWidgets import (QDialog, QProgressDialog, QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog,
                             QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                             QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
                             QListWidget, QScrollArea, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem,
                             QTabWidget, QVBoxLayout, QWidget, QDoubleSpinBox)

from . import __version__, engine, i18n, quality
from . import theme as T
from .analyzer import adapt_levels, recommend
from .i18n import tr
from .settings import LOUDNESS_TARGETS, PRESETS, ChainSettings, TranscribeSettings
from .recorder import AudioRecorder
from .widgets import (SPECTRUM_LAYERS, Chip, FindingItem, LegendToggle, LevelMeter, Logo, MetricTile, ModuleCard,
                      ParamSlider,
                      SpectrumEqView, TimelineView, WaveformView, divider, label, make_app_icon)
from .workers import (AnalyzeWorker, BatchWorker, ExportWorker, PreviewWorker, ThumbWorker, TuneWorker,
                      cleanup_dir)

ROOT = Path(__file__).resolve().parent.parent
VIDEO_EXTS = ["mp4", "m4v", "mov", "mkv", "avi", "webm", "mts", "m2ts", "3gp", "wmv", "flv", "mpg", "mpeg",
              "wav", "mp3", "m4a", "aac", "flac", "ogg", "opus"]
LANGUAGES = ["auto", "nl", "en", "de", "fr", "es", "it", "pt", "pl", "tr", "ar", "sv", "ru", "uk"]
LANGUAGE_NAMES = {"auto": "Automatisch herkennen", "nl": "Nederlands", "en": "Engels", "de": "Duits", "fr": "Frans",
                  "es": "Spaans", "it": "Italiaans", "pt": "Portugees", "pl": "Pools", "tr": "Turks",
                  "ar": "Arabisch", "sv": "Zweeds", "ru": "Russisch", "uk": "Oekraïens"}
WHISPER_MODELS = [("tiny", "tiny · 75 MB · snelst"), ("base", "base · 145 MB"),
                  ("small", "small · 480 MB · aanbevolen"), ("medium", "medium · 1,5 GB · nauwkeurig"),
                  ("large-v3", "large-v3 · 3 GB · beste")]
TAB_DIAGNOSE, TAB_CHAIN, TAB_EXPORT, TAB_BATCH, TAB_LOG = range(5)
PROJECT_EXT = ".viautu"


def file_filter():
    pats = " ".join(f"*.{e} *.{e.upper()}" for e in VIDEO_EXTS)
    return (tr("Video, audio en projecten ({pats} *{ext});;ViAuTu-projecten (*{ext});;Alle bestanden (*)")
            .format(pats=pats, ext=PROJECT_EXT))


def get_path(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
    return obj


def set_path(obj, path, value):
    parts = path.split(".")
    for part in parts[:-1]:
        obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
    setattr(obj, parts[-1], value)


def fmt_time(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def fmt_time_ms(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


# ------------------------------------------------------------------ A/B player

class ABPlayer(QObject):
    """Two synchronised players, so switching between original and processed is gapless."""

    position = pyqtSignal(float)
    playing = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.available = False
        self.active = 1
        self.loaded = False
        self.players, self.outputs = [], []
        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
            self._QMediaPlayer = QMediaPlayer
            for _ in range(2):
                pl, out = QMediaPlayer(), QAudioOutput()
                pl.setAudioOutput(out)
                self.players.append(pl)
                self.outputs.append(out)
            self.players[1].mediaStatusChanged.connect(self._status)
            self.available = True
        except Exception:
            self.players = []
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(lambda: self.position.emit(self.players[self.active].position() / 1000))

    def load(self, a, b):
        if not self.available:
            return
        self.stop()
        for pl, path in zip(self.players, (a, b)):
            pl.setSource(QUrl.fromLocalFile(path))
        self.loaded = True
        self._apply_mute()

    def _apply_mute(self):
        for i, out in enumerate(self.outputs):
            out.setMuted(i != self.active)

    def set_active(self, i):
        self.active = i
        if self.available:
            self._apply_mute()

    def position_ms(self):
        return self.players[self.active].position() if self.available else 0

    def is_playing(self):
        return self.available and self.players[1].playbackState() == self._QMediaPlayer.PlaybackState.PlayingState

    def toggle(self):
        if not self.available or not self.loaded:
            return
        if self.is_playing():
            for pl in self.players:
                pl.pause()
            self.timer.stop()
            self.playing.emit(False)
        else:
            pos = self.position_ms()
            for pl in self.players:
                pl.setPosition(pos)
                pl.play()
            self.timer.start()
            self.playing.emit(True)

    def seek(self, seconds):
        for pl in self.players:
            pl.setPosition(int(seconds * 1000))

    def stop(self):
        if not self.available:
            return
        for pl in self.players:
            pl.stop()
        self.timer.stop()
        self.playing.emit(False)

    def _status(self, status):
        if status == self._QMediaPlayer.MediaStatus.EndOfMedia:
            self.stop()
            self.seek(0)
            self.position.emit(0.0)


class VideoPlayer(QObject):
    """Plays the original video in the editor; the window skips removed ranges while it plays."""

    position = pyqtSignal(float)
    playing = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.available = False
        try:
            import importlib
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
            importlib.import_module("PyQt6.QtMultimediaWidgets")   # the editor's video widget must exist too
            self._QMediaPlayer = QMediaPlayer
            self.player, self.out = QMediaPlayer(), QAudioOutput()
            self.player.setAudioOutput(self.out)
            self.player.playbackStateChanged.connect(
                lambda st: self.playing.emit(st == QMediaPlayer.PlaybackState.PlayingState))
            self.available = True
        except Exception:
            self.player = None
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(lambda: self.position.emit(self.position_s()))
        self.loaded = None

    def attach(self, widget):
        if self.available:
            self.player.setVideoOutput(widget)

    def load(self, path):
        if self.available and path != self.loaded:
            self.player.setSource(QUrl.fromLocalFile(path))
            self.loaded = path

    def position_s(self):
        return self.player.position() / 1000 if self.available else 0.0

    def is_playing(self):
        return self.available and self.player.playbackState() == self._QMediaPlayer.PlaybackState.PlayingState

    def toggle(self):
        if not self.available or not self.loaded:
            return
        if self.is_playing():
            self.player.pause()
            self.timer.stop()
        else:
            self.player.play()
            self.timer.start()

    def pause(self):
        if self.is_playing():
            self.toggle()

    def seek(self, t):
        if self.available:
            self.player.setPosition(int(max(t, 0) * 1000))
            self.position.emit(max(t, 0))

    def set_muted(self, muted):
        if self.available:
            self.out.setMuted(muted)


# ------------------------------------------------------------------ main window

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.qs = QSettings("ViAuTu", "Studio")
        self.settings = self._load_json("chain", ChainSettings.from_dict, ChainSettings)
        self.ts = self._load_json("transcribe", lambda d: TranscribeSettings(**d), TranscribeSettings)
        self.user_presets = self._load_json("user_presets", dict, dict)
        self.recent = self._load_json("recent", list, list)
        self.recommended = None
        self.analysis = None
        self.findings = []
        self.tune_report = None
        self.file_info = None
        self.last_metrics = None
        self.last_output = None
        self.input_path = None
        self.workers = set()
        self.export_worker = self.tune_worker = self.batch_worker = self.preview_worker = None
        self.preview_pending = False
        self.preview_stale = True
        self.play_after_render = False
        self.preview_counter = 0
        self.preview_dirs = []
        self.tmp = tempfile.mkdtemp(prefix="viautu_studio_")
        self.applying = False

        self.player = ABPlayer()
        self.player.position.connect(self._on_play_position)
        self.player.playing.connect(self._on_playing)
        self.video = VideoPlayer()
        self.video.position.connect(self._on_video_position)
        self.video.playing.connect(lambda on: self.btn_vplay.setText("❚❚" if on else "▶"))
        self.cuts, self.cut_undo, self.cut_redo = [], [], []
        self.light_mode = self.qs.value("light_mode", False, type=bool)
        self.recorder = AudioRecorder()
        self.recorder.levels.connect(lambda pk, rms, clip: self._on_levels(pk, rms, clip))
        self.recorder.error.connect(self._on_record_error)
        self.rec_timer = QTimer(self)
        self.rec_timer.setInterval(200)
        self.rec_timer.timeout.connect(self._update_rec_time)
        self.project = None             # {"path": ..., "name": ...}
        self.project_dirty = False
        self.pending_project = None
        self.thumb_pixmap = None
        self.thumb_worker = None

        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.render_preview)

        self.setWindowTitle("ViAuTu Studio")
        self.setWindowIcon(make_app_icon())
        self.setMinimumSize(960, 640)
        self.resize(1560, 960)
        self.setAcceptDrops(True)
        self._build_all()
        geo = self.qs.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        if not engine.ffmpeg_available():
            QTimer.singleShot(300, lambda: QMessageBox.critical(
                self, tr("FFmpeg ontbreekt"),
                tr("FFmpeg en ffprobe zijn niet gevonden in PATH.\nInstalleer FFmpeg (zie README) en start "
                   "ViAuTu opnieuw.")))

    # ---------------------------------------------------------- persistence

    def _load_json(self, key, factory, default):
        try:
            data = json.loads(self.qs.value(key, "") or "null")
            return factory(data) if data is not None else default()
        except Exception:
            return default()

    def _restore_view_state(self):
        split = self.qs.value("splitter")
        if split is not None:
            self.splitter.restoreState(split)
        self.chk_match.setChecked(self.qs.value("match_loudness", True, type=bool))
        self.chk_live.setChecked(self.qs.value("live_preview", True, type=bool))
        self.chk_auto_ai.setChecked(self.qs.value("auto_ai", False, type=bool))
        idx = self.cmb_len.findData(self.qs.value("preview_len", 15, type=int))
        if idx >= 0:
            self.cmb_len.setCurrentIndex(idx)
        layers = self._load_json("spectrum_layers", dict, dict)
        for key, toggle in self.legend_toggles.items():
            toggle.setChecked(bool(layers.get(key, self.spectrum.layers[key])))
            self.spectrum.set_layer(key, toggle.isChecked())
        i = self.cmb_eq_range.findData(self.qs.value("eq_range", 18, type=int))
        self.cmb_eq_range.setCurrentIndex(max(i, 0))
        self.tile_q.setVisible(not self.light_mode)

    def _save_state(self):
        self.qs.setValue("chain", json.dumps(self.settings.to_dict()))
        self.qs.setValue("transcribe", json.dumps(self.ts.__dict__))
        self.qs.setValue("user_presets", json.dumps(self.user_presets))
        self.qs.setValue("recent", json.dumps(self.recent))
        self.qs.setValue("language", i18n.language())
        self.qs.setValue("geometry", self.saveGeometry())
        self.qs.setValue("splitter", self.splitter.saveState())
        self.qs.setValue("match_loudness", self.chk_match.isChecked())
        self.qs.setValue("live_preview", self.chk_live.isChecked())
        self.qs.setValue("auto_ai", self.chk_auto_ai.isChecked())
        self.qs.setValue("preview_len", self.cmb_len.currentData())
        self.qs.setValue("eq_range", self.cmb_eq_range.currentData())
        self._save_layers()
        self.qs.sync()

    def _save_layers(self):
        if hasattr(self, "legend_toggles"):
            self.qs.setValue("spectrum_layers", json.dumps({k: t.isChecked() for k, t in self.legend_toggles.items()}))

    # ---------------------------------------------------------- layout

    def _build_all(self):
        self.bindings = []
        self.menu_bindings = []
        root = QWidget()
        root.setObjectName("Root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._build_topbar())
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._build_stage())
        self.splitter.addWidget(self._build_inspector())
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([960, 600])
        lay.addWidget(self.splitter, 1)
        lay.addWidget(self._build_statusbar())
        self.setCentralWidget(root)
        self._build_menu()
        self._restore_view_state()
        self.spectrum.set_settings(self.settings)
        self._refresh_controls()
        self._update_buttons()

    def _build_topbar(self):
        bar = QFrame()
        bar.setObjectName("TopBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(18, 12, 18, 12)
        h.setSpacing(14)
        h.addWidget(Logo(38))
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label("ViAuTu Studio", "H1"))
        titles.addWidget(label(tr("Spraak verstaanbaar maken · analyse · AI-afstemming"), "Faint"))
        h.addLayout(titles)
        h.addSpacing(24)
        info = QVBoxLayout()
        info.setSpacing(4)
        self.lbl_project = label("", "Dim")
        self.lbl_project.setVisible(False)
        self.lbl_project.setToolTip(tr("Huidig project: Bestand → Project opslaan (Ctrl+S)"))
        info.addWidget(self.lbl_project)
        self.lbl_file = label(tr("Geen bestand geopend"), "H3")
        info.addWidget(self.lbl_file)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chips = [Chip() for _ in range(5)]
        for c in self.chips:
            c.setVisible(False)
            chips.addWidget(c)
        chips.addStretch()
        info.addLayout(chips)
        h.addLayout(info, 1)

        self.btn_open = QPushButton(tr("Openen"))
        self.btn_open.setToolTip(tr("Video of audio openen (Ctrl+O). Je kunt ook een bestand op het venster slepen."))
        self.btn_open.clicked.connect(self.choose_file)
        self.btn_analyze = QPushButton(tr("Analyseren"))
        self.btn_analyze.setToolTip(tr("Opnieuw analyseren en aanbevolen instellingen toepassen (Ctrl+R)"))
        self.btn_analyze.clicked.connect(self.start_analysis)
        self.btn_ai = QPushButton("✦  " + tr("AI-afstemming"))
        self.btn_ai.setProperty("variant", "ai")
        self.btn_ai.setToolTip(tr("Probeert varianten van de instellingen op een fragment en laat een AI-model\n"
                                  "voor spraakkwaliteit (DNSMOS) de beste kiezen. Duurt ongeveer een minuut."))
        self.btn_ai.clicked.connect(self.start_tune)
        self.btn_export = QPushButton(tr("Exporteren"))
        self.btn_export.setProperty("variant", "primary")
        self.btn_export.setToolTip(tr("Volledige video verwerken en opslaan (Ctrl+E)"))
        self.btn_export.clicked.connect(self.start_export)
        for b in (self.btn_open, self.btn_analyze, self.btn_ai, self.btn_export):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            h.addWidget(b)
        return bar

    def _card(self, title=None, right=None):
        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        v.setContentsMargins(16, 12, 16, 14)
        v.setSpacing(8)
        if title:
            head = QHBoxLayout()
            head.addWidget(label(title, "Overline"))
            head.addStretch()
            for w in right or []:
                head.addWidget(w)
            v.addLayout(head)
        return card, v

    def _build_stage(self):
        """Left side: a switch between the sound view and the video editor."""
        stage = QWidget()
        v = QVBoxLayout(stage)
        v.setContentsMargins(18, 12, 14, 0)
        v.setSpacing(0)
        switch = QHBoxLayout()
        switch.setSpacing(0)
        self.btn_view_sound = QPushButton("♪  " + tr("Geluid"))
        self.btn_view_video = QPushButton("▣  " + tr("Video bewerken"))
        self.btn_view_rec = QPushButton("●  " + tr("Opnemen"))
        grp = QButtonGroup(self.btn_view_sound)
        for b, pos, i in ((self.btn_view_sound, "left", 0), (self.btn_view_video, "mid", 1),
                          (self.btn_view_rec, "right", 2)):
            b.setCheckable(True)
            b.setProperty("variant", "seg")
            b.setProperty("pos", pos)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            grp.addButton(b)
            b.clicked.connect(lambda _=False, i=i: self.set_stage_page(i))
            switch.addWidget(b)
        self.btn_view_sound.setChecked(True)
        self.btn_view_sound.setToolTip(tr("Geluid analyseren, beluisteren en afstellen (F2)"))
        self.btn_view_video.setToolTip(tr("Video knippen: begin en eind, stukken eruit, lange stiltes (F3)"))
        self.btn_view_rec.setToolTip(tr("Geluid opnemen via een microfoon, met live niveaumeter (F4)"))
        switch.addStretch()
        v.addLayout(switch)
        self.stage_stack = QStackedWidget()
        # Small screens scroll instead of squeezing graphs and meters on top of each other
        for page, min_h in ((self._build_sound_page(), 900), (self._build_editor_page(), 860),
                            (self._build_record_page(), 720)):
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            page.setMinimumHeight(min_h)
            area.setWidget(page)
            self.stage_stack.addWidget(area)
        v.addWidget(self.stage_stack, 1)
        return stage

    def _build_sound_page(self):
        stage = QWidget()
        v = QVBoxLayout(stage)
        v.setContentsMargins(0, 12, 0, 16)
        v.setSpacing(14)

        self.chip_speech = Chip()
        self.chip_speech.setVisible(False)
        card, cv = self._card(tr("Overzicht"), [self.chip_speech])
        self.wave = WaveformView()
        self.wave.placeholder = tr("Sleep een video hierheen of klik op Openen")
        self.wave.previewMoved.connect(lambda _: self.schedule_preview(0))
        cv.addWidget(self.wave)

        tr_row = QHBoxLayout()
        tr_row.setSpacing(10)
        self.btn_play = QPushButton("▶")
        self.btn_play.setObjectName("Play")
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.setToolTip(tr("Afspelen / pauzeren (spatiebalk)"))
        self.btn_play.clicked.connect(self.toggle_play)
        tr_row.addWidget(self.btn_play)
        self.btn_a = QPushButton("A  " + tr("Origineel"))
        self.btn_b = QPushButton("B  " + tr("Verbeterd"))
        grp = QButtonGroup(self.btn_a)
        for b, pos in ((self.btn_a, "left"), (self.btn_b, "right")):
            b.setCheckable(True)
            b.setProperty("variant", "seg")
            b.setProperty("pos", pos)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            grp.addButton(b)
        (self.btn_a if self.player.active == 0 else self.btn_b).setChecked(True)
        self.btn_a.setToolTip(tr("Origineel beluisteren (toets A)"))
        self.btn_b.setToolTip(tr("Bewerkte versie beluisteren (toets B)"))
        self.btn_a.clicked.connect(lambda: self.set_ab(0))
        self.btn_b.clicked.connect(lambda: self.set_ab(1))
        seg = QHBoxLayout()
        seg.setSpacing(0)
        seg.addWidget(self.btn_a)
        seg.addWidget(self.btn_b)
        tr_row.addLayout(seg)
        self.lbl_time = label("0:00 / 0:00", "Dim")
        self.lbl_time.setMinimumWidth(90)
        tr_row.addWidget(self.lbl_time)
        tr_row.addStretch()
        self.lbl_preview = label("", "Faint")
        tr_row.addWidget(self.lbl_preview)
        self.chk_match = QCheckBox(tr("Volume-gematcht"))
        self.chk_match.setToolTip(tr("Origineel en bewerkt even luid afspelen, zodat je eerlijk de klank vergelijkt.\n"
                                     "Uit: het origineel klinkt zo zacht als het werkelijk is."))
        self.chk_match.toggled.connect(lambda _: (self.schedule_preview(0), self._sync_menu()))
        self.chk_live = QCheckBox(tr("Live"))
        self.chk_live.setToolTip(tr("Preview automatisch opnieuw renderen na elke wijziging"))
        self.chk_live.toggled.connect(lambda _: self._sync_menu())
        self.cmb_len = QComboBox()
        for s in (10, 15, 30, 60):
            self.cmb_len.addItem(f"{s} s", s)
        self.cmb_len.setCurrentIndex(1)
        self.cmb_len.setToolTip(tr("Lengte van het previewfragment"))
        self.cmb_len.currentIndexChanged.connect(self._on_len_changed)
        self.chk_monitor = QCheckBox(tr("Ruis-monitor"))
        self.chk_monitor.setToolTip(tr("B speelt af wat de ruisonderdrukking weghaalt (luider gemaakt).\n"
                                       "Hoor je daar stem in, dan staat de ruisonderdrukking te sterk."))
        self.chk_monitor.toggled.connect(self._on_monitor_toggled)
        for w in (self.chk_match, self.chk_monitor, self.chk_live, self.cmb_len):
            tr_row.addWidget(w)
        cv.addLayout(tr_row)
        v.addWidget(card)

        self.spectrum = SpectrumEqView()
        self.spectrum.edited.connect(lambda: self.on_settings_changed("graph"))
        self.spectrum.editFinished.connect(lambda: self.schedule_preview(250))
        tools = []
        for txt, fn, tip in (("−", lambda: self.spectrum.zoom(1.25), tr("Uitzoomen (of scroll in de grafiek)")),
                             ("+", lambda: self.spectrum.zoom(0.8), tr("Inzoomen (of scroll in de grafiek)")),
                             (tr("Spraak"), lambda: self.spectrum.set_view(80, 8000), tr("Spraakbereik: 80 Hz – 8 kHz")),
                             (tr("Medeklinkers"), lambda: self.spectrum.set_view(800, 6000),
                              tr("Medeklinkerbereik: 800 Hz – 6 kHz, waar de verstaanbaarheid zit")),
                             (tr("Alles"), self.spectrum.reset_view, tr("Volledig bereik: 20 Hz – 20 kHz"))):
            b = QPushButton(txt)
            b.setProperty("variant", "ghost")
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            tools.append(b)
        self.cmb_eq_range = QComboBox()
        for db in (6, 12, 18, 24):
            self.cmb_eq_range.addItem(f"EQ ±{db} dB", db)
        self.cmb_eq_range.setToolTip(tr("Bereik van de rechter as (EQ-versterking): kleiner = fijner afstellen"))
        self.cmb_eq_range.currentIndexChanged.connect(
            lambda _: self.spectrum.set_eq_range(self.cmb_eq_range.currentData()))
        tools.append(self.cmb_eq_range)
        card, cv = self._card(tr("Spectrum & equalizer"), tools)
        cv.addWidget(self.spectrum, 1)
        legend = QGridLayout()
        legend.setHorizontalSpacing(6)
        legend.setVerticalSpacing(6)
        self.legend_toggles = {}
        for i, (key, (colour, style, text, tip)) in enumerate(SPECTRUM_LAYERS.items()):
            t = LegendToggle(colour, style, tr(text), tr(tip))
            t.toggled.connect(lambda on, k=key: (self.spectrum.set_layer(k, on), self._save_layers()))
            self.legend_toggles[key] = t
            legend.addWidget(t, i // 4, i % 4)
        cv.addLayout(legend)
        cv.addWidget(label(tr("Horizontaal: frequentie (logaritmisch). Linker as: niveau van het spectrum in dB "
                              "(0 = hoogste piek). Rechter as: versterking van de EQ in dB. In de grafiek: scroll = "
                              "zoomen, slepen = verschuiven, dubbelklik = alles tonen. Op een knooppunt: slepen = "
                              "frequentie en versterking, scroll = breedte (Q), dubbelklik = 0 dB, rechtsklik = aan/uit. "
                              "Klik op een legenda-item om die laag te tonen of te verbergen."), "Faint", wrap=True))
        v.addWidget(card, 1)

        meters = QHBoxLayout()
        meters.setSpacing(12)
        self.tile_lufs = MetricTile(tr("Luidheid"), "LUFS", -60, -6, good="target",
                                    tip=tr("Integrated loudness (EBU R128). Doel voor spraak: −16 LUFS."))
        self.tile_snr = MetricTile(tr("Signaal / ruis"), "dB", 0, 50, good="higher", decimals=0,
                                   tip=tr("Verschil tussen spraakniveau en achtergrondruis. Boven 25 dB is prettig."))
        self.tile_pres = MetricTile(tr("Medeklinkers"), tr("dB tekort"), 0, 20, good="lower", decimals=1,
                                    tip=tr("Hoeveel het bereik 1–4 kHz (medeklinkers) onder normale spraak ligt.\n"
                                           "Dit bepaalt grotendeels de verstaanbaarheid."))
        self.tile_spread = MetricTile(tr("Volumeverschil"), "dB", 0, 25, good="lower", decimals=0,
                                      tip=tr("Verschil tussen zachte en luide stukken spraak (10e–90e percentiel)."))
        self.tile_q = MetricTile(tr("Spraakkwaliteit"), "/ 5", 1, 5, good="higher", decimals=2,
                                 tip=tr("DNSMOS (Microsoft): door een AI-model voorspelde beoordeling door "
                                        "luisteraars.\nGemeten op het previewfragment, beide versies op gelijk "
                                        "volume."))
        self.tiles = (self.tile_lufs, self.tile_snr, self.tile_pres, self.tile_spread, self.tile_q)
        for t in self.tiles:
            meters.addWidget(t)
        v.addLayout(meters)
        return stage

    def _build_editor_page(self):
        """Video editor: player, timeline with thumbnails, cut tools and automatic pause removal."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 16)
        v.setSpacing(12)

        card, cv = self._card(tr("Video"))
        self.video_holder = QVBoxLayout()
        self.video_widget = None
        if self.video.available:
            from PyQt6.QtMultimediaWidgets import QVideoWidget
            self.video_widget = QVideoWidget()
            self.video_widget.setMinimumHeight(240)
            self.video_widget.setStyleSheet("background: #000;")
            self.video.attach(self.video_widget)
            cv.addWidget(self.video_widget, 1)
        else:
            cv.addWidget(label(tr("Videoweergave niet beschikbaar (QtMultimedia ontbreekt)."), "Dim"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_vplay = QPushButton("▶")
        self.btn_vplay.setObjectName("Play")
        self.btn_vplay.setToolTip(tr("Afspelen / pauzeren (spatiebalk). Weggeknipte stukken worden overgeslagen."))
        self.btn_vplay.clicked.connect(self.video_toggle)
        row.addWidget(self.btn_vplay)
        for txt, fn, tip in (("⏮", lambda: self.video_seek(0.0), tr("Naar het begin (Home)")),
                             ("◀", lambda: self.video_step(-1), tr("Eén beeld terug (←)")),
                             ("▶", lambda: self.video_step(1), tr("Eén beeld vooruit (→)"))):
            b = QPushButton(txt)
            b.setProperty("variant", "ghost")
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(b)
        self.lbl_vtime = label("0:00.00 / 0:00.00", "Dim")
        self.lbl_vtime.setMinimumWidth(150)
        row.addWidget(self.lbl_vtime)
        row.addStretch()
        self.chk_vmute = QCheckBox(tr("Origineel geluid"))
        self.chk_vmute.setChecked(True)
        self.chk_vmute.setToolTip(tr("Het originele geluid van de video meespelen. Het verbeterde geluid hoor je in "
                                     "Geluid en na het exporteren."))
        self.chk_vmute.toggled.connect(lambda on: self.video.set_muted(not on))
        row.addWidget(self.chk_vmute)
        self.lbl_out_dur = label("", "H3")
        row.addWidget(self.lbl_out_dur)
        cv.addLayout(row)
        v.addWidget(card, 3)

        card, cv = self._card(tr("Tijdlijn"))
        self.timeline = TimelineView()
        self.timeline.seek.connect(self.video_seek)
        self.timeline.selectionChanged.connect(lambda a, b: self._update_edit_buttons())
        cv.addWidget(self.timeline)
        cv.addSpacing(4)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.edit_buttons = {}
        for key, txt, fn, tip in (
                ("in", tr("[ Begin"), self.edit_set_in, tr("Begin van de selectie op de afspeelkop (I)")),
                ("out", tr("Eind ]"), self.edit_set_out, tr("Eind van de selectie op de afspeelkop (O)")),
                ("cut", tr("✂  Selectie eruit"), self.edit_cut_selection, tr("Haal de selectie uit de video (Delete)")),
                ("keep", tr("Alleen selectie houden"), self.edit_keep_selection,
                 tr("Haal alles vóór en na de selectie weg (trimmen)")),
                ("undo", tr("↶ Ongedaan"), self.edit_undo, tr("Laatste knip ongedaan maken (Ctrl+Z)")),
                ("redo", tr("↷ Opnieuw"), self.edit_redo, tr("Opnieuw uitvoeren (Ctrl+Shift+Z)")),
                ("clear", tr("Alles herstellen"), self.edit_clear, tr("Alle knippen weghalen: de volledige video"))):
            b = QPushButton(txt)
            b.setToolTip(tip)
            if key in ("undo", "redo", "clear"):
                b.setProperty("variant", "ghost")
            b.clicked.connect(lambda _=False, fn=fn: fn())
            self.edit_buttons[key] = b
            tools.addWidget(b)
        tools.addStretch()
        cv.addLayout(tools)
        cv.addWidget(label(tr("Klik in de tijdlijn om de afspeelkop te zetten, sleep om een stuk te selecteren "
                              "(Shift+klik verlengt de selectie). Scroll = zoomen, Shift+scroll = verschuiven, "
                              "dubbelklik = alles tonen. Rood gearceerd = wordt weggeknipt."), "Faint", wrap=True))
        v.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(12)
        card, cv = self._card(tr("Lange stiltes wegknippen"))
        cv.addWidget(label(tr("Knipt pauzes zonder spraak automatisch weg (jump cuts). Gebruikt de spraakdetectie "
                              "van de analyse."), "Dim", wrap=True))
        form = QGridLayout()
        self.spn_pause = QDoubleSpinBox()
        self.spn_pause.setRange(0.3, 10.0)
        self.spn_pause.setSingleStep(0.1)
        self.spn_pause.setValue(1.0)
        self.spn_pause.setSuffix(" s")
        self.spn_pad = QDoubleSpinBox()
        self.spn_pad.setRange(0.05, 2.0)
        self.spn_pad.setSingleStep(0.05)
        self.spn_pad.setValue(0.25)
        self.spn_pad.setSuffix(" s")
        form.addWidget(label(tr("Pauzes langer dan"), "Dim"), 0, 0)
        form.addWidget(self.spn_pause, 0, 1)
        form.addWidget(label(tr("Ruimte rond spraak laten"), "Dim"), 1, 0)
        form.addWidget(self.spn_pad, 1, 1)
        cv.addLayout(form)
        b = QPushButton(tr("Stiltes wegknippen"))
        b.setProperty("variant", "primary")
        b.clicked.connect(self.edit_remove_pauses)
        self.edit_buttons["pauses"] = b
        cv.addWidget(b)
        row.addWidget(card, 1)
        card, cv = self._card(tr("Weggeknipt"))
        self.cut_list = QListWidget()
        self.cut_list.setMaximumHeight(130)
        self.cut_list.itemDoubleClicked.connect(lambda it: self.video_seek(it.data(Qt.ItemDataRole.UserRole)[0]))
        cv.addWidget(self.cut_list)
        b = QPushButton(tr("Geselecteerde knip terugzetten"))
        b.setProperty("variant", "ghost")
        b.clicked.connect(self.edit_restore_selected)
        self.edit_buttons["restore"] = b
        cv.addWidget(b)
        row.addWidget(card, 1)
        v.addLayout(row)
        return page

    def _build_record_page(self):
        """Record from a microphone with a live level meter; the recording opens for analysis."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 16)
        v.setSpacing(12)
        card, cv = self._card(tr("Audio-ingang"))
        row = QHBoxLayout()
        self.cmb_input = QComboBox()
        self.cmb_input.setMinimumWidth(180)
        self.cmb_input.currentIndexChanged.connect(lambda _: self._start_input())
        row.addWidget(label(tr("Microfoon"), "Dim"))
        row.addWidget(self.cmb_input, 1)
        b = QPushButton(tr("Vernieuwen"))
        b.setProperty("variant", "ghost")
        b.setToolTip(tr("Lijst met microfoons opnieuw ophalen (bijvoorbeeld na het insteken van een USB-microfoon)"))
        b.clicked.connect(self._fill_inputs)
        row.addWidget(b)
        self.cmb_rec_channels = QComboBox()
        self.cmb_rec_channels.addItem(tr("Mono (spraak)"), 1)
        self.cmb_rec_channels.addItem(tr("Stereo"), 2)
        self.cmb_rec_channels.currentIndexChanged.connect(lambda _: self._start_input())
        row.addWidget(self.cmb_rec_channels)
        cv.addLayout(row)
        self.sl_rec_gain = ParamSlider(tr("Ingangsvolume"), 0, 100, 1, 0, "%",
                                       tip=tr("Volume waarmee de microfoon wordt opgenomen. Rood in de meter = te hard."))
        self.sl_rec_gain.setValue(100)
        self.sl_rec_gain.valueChanged.connect(lambda v: self.recorder.set_volume(v / 100))
        cv.addWidget(self.sl_rec_gain)
        self.chk_rec_monitor = QCheckBox(tr("Meeluisteren (alleen met koptelefoon!)"))
        self.chk_rec_monitor.setToolTip(tr("Je hoort de microfoon live terug. Met luidsprekers ontstaat rondzingen."))
        self.chk_rec_monitor.toggled.connect(self.recorder.set_monitor)
        cv.addWidget(self.chk_rec_monitor)
        v.addWidget(card)

        card, cv = self._card(tr("Live niveau"))
        self.meter = LevelMeter()
        cv.addWidget(self.meter, 1)          # a taller window gives a taller history
        self.lbl_levels = label("", "H3")
        cv.addWidget(self.lbl_levels)
        cv.addWidget(label(tr("Richt op pieken rond −12 tot −6 dBFS (geel). Rood of CLIP = te hard: zet het "
                              "ingangsvolume lager of ga verder van de microfoon. Spraak die alleen in het groen "
                              "blijft, kan ViAuTu later nog versterken."), "Faint", wrap=True))
        v.addWidget(card, 1)

        card, cv = self._card(tr("Opname"))
        row = QHBoxLayout()
        self.btn_record = QPushButton("●  " + tr("Opnemen"))
        self.btn_record.setMinimumHeight(44)
        self.btn_record.setStyleSheet(f"QPushButton {{ background: {T.BAD}; color: white; border: none; "
                                      f"font-size: 11pt; padding: 8px 22px; border-radius: 10px; }}"
                                      f"QPushButton:disabled {{ background: {T.BG3}; color: {T.TEXT_FAINT}; }}")
        self.btn_record.clicked.connect(self.toggle_recording)
        row.addWidget(self.btn_record)
        self.lbl_rec_time = label("0:00.0", "H1")
        row.addWidget(self.lbl_rec_time)
        row.addStretch()
        self.chk_rec_open = QCheckBox(tr("Na stoppen openen en analyseren"))
        self.chk_rec_open.setChecked(True)
        row.addWidget(self.chk_rec_open)
        cv.addLayout(row)
        self.lbl_rec_dir = label("", "Faint", wrap=True)
        cv.addWidget(self.lbl_rec_dir)
        self.rec_list = QListWidget()
        self.rec_list.setMaximumHeight(110)
        self.rec_list.setToolTip(tr("Dubbelklik om een opname te openen"))
        self.rec_list.itemDoubleClicked.connect(lambda it: self.open_file(it.data(Qt.ItemDataRole.UserRole)))
        cv.addWidget(self.rec_list)
        v.addWidget(card)
        if not self.recorder.available:
            self.btn_record.setEnabled(False)
            cv.addWidget(label(tr("Opnemen niet beschikbaar (QtMultimedia ontbreekt)."), "Dim"))
        return page

    def _build_inspector(self):
        frame = QFrame()
        frame.setObjectName("Inspector")
        frame.setMinimumWidth(400)
        v = QVBoxLayout(frame)
        v.setContentsMargins(10, 8, 10, 10)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_diagnose(), tr("Diagnose"))
        self.tabs.addTab(self._tab_chain(), tr("Keten"))
        self.tabs.addTab(self._tab_export(), tr("Export"))
        self.tabs.addTab(self._tab_batch(), tr("Batch"))
        self.tabs.addTab(self._tab_log(), tr("Log"))
        v.addWidget(self.tabs)
        return frame

    def _scroll(self, inner):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setWidget(inner)
        return sa

    # --- Diagnosis
    def _tab_diagnose(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(6, 8, 8, 8)
        v.setSpacing(10)
        card, cv = self._card(tr("Bron"))
        self.src_grid = QGridLayout()
        self.src_grid.setHorizontalSpacing(18)
        self.src_grid.setVerticalSpacing(5)
        cv.addLayout(self.src_grid)
        v.addWidget(card)

        head = QHBoxLayout()
        head.addWidget(label(tr("Bevindingen & genomen maatregelen"), "H2"))
        head.addStretch()
        b = QPushButton(tr("Aanbevolen toepassen"))
        b.setToolTip(tr("Alle instellingen terugzetten naar de aanbeveling van de analyse"))
        b.clicked.connect(lambda: self.apply_preset("auto"))
        head.addWidget(b)
        v.addLayout(head)
        self.findings_box = QVBoxLayout()
        self.findings_box.setSpacing(8)
        self.findings_box.addWidget(label(tr("Open een video: de analyse start automatisch en kiest de beste "
                                             "instellingen."), "Dim", wrap=True))
        v.addLayout(self.findings_box)

        v.addSpacing(6)
        card, cv = self._card("✦  " + tr("AI-afstemming"))
        cv.addWidget(label(tr("Na de analyse kan een AI-model voor spraakkwaliteit (DNSMOS) varianten van de "
                              "instellingen beluisteren en de beste kiezen: ruisonderdrukking, presence, klankbalans "
                              "en dynamiek."), "Dim", wrap=True))
        self.chk_auto_ai = QCheckBox(tr("Automatisch uitvoeren na elke analyse"))
        self.chk_auto_ai.toggled.connect(lambda _: self._sync_menu())
        cv.addWidget(self.chk_auto_ai)
        self.tune_box = QVBoxLayout()
        self.tune_box.setSpacing(4)
        cv.addLayout(self.tune_box)
        if not quality.available():
            cv.addWidget(label(tr("DNSMOS-model of onnxruntime ontbreekt; AI-afstemming is uitgeschakeld."),
                               "Faint", wrap=True))
        v.addWidget(card)
        v.addStretch()
        return self._scroll(inner)

    # --- Chain
    def _bind(self, widget, path, kind):
        self.bindings.append((widget, path, kind))
        if kind in ("slider", "check"):
            sig = widget.valueChanged if kind == "slider" else widget.toggled
            sig.connect(lambda val, p=path: self._ui_set(p, val))
        elif kind == "combo":
            widget.currentIndexChanged.connect(lambda _, w=widget, p=path: self._ui_set(p, w.currentData()))
        return widget

    def _slider(self, path, text, lo, hi, step=0.1, dec=1, unit="", log=False, tip=""):
        return self._bind(ParamSlider(text, lo, hi, step, dec, unit, log, tip), path, "slider")

    def _check(self, path, text, tip=""):
        cb = QCheckBox(text)
        if tip:
            cb.setToolTip(tip)
        return self._bind(cb, path, "check")

    def _combo(self, path, items, tip=""):
        cb = QComboBox()
        for data, text in items:
            cb.addItem(text, data)
        if tip:
            cb.setToolTip(tip)
        return self._bind(cb, path, "combo")

    def _row(self, text, widget):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 2, 0, 2)
        lbl = label(text, "Dim")
        lbl.setFixedWidth(124)
        h.addWidget(lbl)
        h.addWidget(widget, 1)
        return w

    def _module(self, number, title, hint, switch_path=None):
        card = ModuleCard(title, hint, switchable=switch_path is not None, number=number)
        if switch_path:
            self.bindings.append((card, switch_path, "module"))
            card.toggled.connect(lambda val, p=switch_path: self._ui_set(p, val))
        return card

    def _tab_chain(self):
        outer = QWidget()
        ov = QVBoxLayout(outer)
        ov.setContentsMargins(6, 8, 4, 0)
        ov.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label(tr("Preset"), "Dim"))
        self.cmb_preset = QComboBox()
        self.cmb_preset.setMinimumWidth(220)
        self.cmb_preset.activated.connect(lambda _: self.apply_preset(self.cmb_preset.currentData()))
        top.addWidget(self.cmb_preset, 1)
        b = QPushButton(tr("Opslaan…"))
        b.setToolTip(tr("Huidige instellingen als eigen preset bewaren"))
        b.clicked.connect(self.save_user_preset)
        top.addWidget(b)
        b = QPushButton(tr("Verwijderen"))
        b.setProperty("variant", "ghost")
        b.clicked.connect(self.delete_user_preset)
        top.addWidget(b)
        ov.addLayout(top)
        self._fill_presets(self.qs.value("preset", "auto"))

        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 4, 6, 12)
        v.setSpacing(10)

        m = self._module(1, tr("Ingang"), tr("Versterking vóór de keten; zachte opnames eerst op niveau brengen"))
        m.add(self._slider("pre_gain_db", tr("Versterking"), -12, 48, 0.5, 1, "dB",
                           tip=tr("Brengt het spraakniveau naar ongeveer −24 dBFS vóór de rest van de keten.")))
        m.add(self._check("mono", tr("Naar mono mixen (aanbevolen voor spraak)")))
        v.addWidget(m)

        m = self._module(2, tr("Reparatie"), tr("Clipping, klikken en netbrom"))
        m.add(self._check("declip", tr("Declipper — herstelt afgekapte pieken")))
        m.add(self._check("declick", tr("Declicker — verwijdert korte tikken en klikken")))
        m.add(self._check("hum_enabled", tr("Netbrom verwijderen")))
        hum = QWidget()
        hh = QHBoxLayout(hum)
        hh.setContentsMargins(26, 0, 0, 0)
        hh.addWidget(self._combo("hum_freq", [(50, tr("50 Hz (Europa)")), (60, tr("60 Hz (VS)"))]))
        hh.addWidget(self._combo("hum_harmonics", [(n, tr("{n} harmonischen").format(n=n)) for n in range(1, 7)]))
        m.add(hum)
        v.addWidget(m)

        m = self._module(3, tr("Filters"), tr("Laag- en hoogafsnijding"))
        m.add(self._check("highpass_enabled", tr("Laagafsnijding (dreun, wind, handling)")))
        m.add(self._slider("highpass_hz", tr("Laag af vanaf"), 20, 400, 1, 0, "Hz", log=True))
        m.add(self._check("highpass_steep", tr("Steil (24 dB/oct)")))
        m.add(self._check("lowpass_enabled", tr("Hoogafsnijding (sis boven de stem)")))
        m.add(self._slider("lowpass_hz", tr("Hoog af vanaf"), 2000, 20000, 10, 0, "Hz", log=True))
        v.addWidget(m)

        m = self._module(4, tr("Ruisonderdrukking"), tr("Spectraal (FFT), neuraal (RNNoise) of beide"))
        m.add(self._row(tr("Methode"), self._combo("denoise_mode", self._denoise_items())))
        m.add(self._slider("fft_reduction_db", tr("Spectraal sterkte"), 1, 40, 0.5, 1, "dB",
                           tip=tr("8–12 dB is meestal genoeg; hoger kan stemmen metalig maken.")))
        m.add(self._slider("noise_floor_db", tr("Ruisvloer"), -80, -20, 0.5, 1, "dB"))
        m.add(self._check("track_noise", tr("Ruisvloer automatisch volgen")))
        models = [(k, tr(v)) for k, v in engine.rnn_models_available().items()] or [("std", tr("ontbreekt"))]
        m.add(self._row(tr("Neuraal model"), self._combo("rnn_model", models)))
        m.add(self._slider("rnn_mix", tr("Neuraal mix"), 0, 1, 0.05, 2, "",
                           tip=tr("1.00 = volledig gefilterd, lager mengt het origineel terug (natuurlijker).")))
        m.add(self._slider("fft_smoothing", tr("Gladheid"), 0, 30, 1, 0, "",
                           tip=tr("Strijkt de spectrale filtering glad. Hoger = minder 'muzikale' ruis "
                                  "(tjirpende restjes), te hoog = iets doffer. 6–12 is meestal goed.")))
        m.add(self._check("noise_print", tr("Ruisprofiel leren uit een pauze in de opname"),
                          tip=tr("De spectrale ruisonderdrukking luistert eerst naar een stuk zonder spraak en weet "
                                 "dan precies welke ruis weg moet. Meestal veel effectiever dan raden.")))
        self.lbl_noise_print = label("", "Faint", wrap=True)
        m.add(self.lbl_noise_print)
        m.add(divider())
        m.add(self._check("gate_enabled", tr("Expander tussen zinnen (ruis in stiltes dempen)")))
        m.add(self._slider("gate_threshold_db", tr("Drempel"), -80, -20, 0.5, 1, "dB"))
        m.add(self._slider("gate_range_db", tr("Demping"), 0, 30, 0.5, 1, "dB"))
        v.addWidget(m)

        m = self._module(5, tr("Equalizer"), tr("Klankbalans · ook te bewerken in de grafiek"), "eq_enabled")
        names = [tr("Body (laag-shelf)"), tr("Modder (piek)"), tr("Presence (piek)"), tr("Helderheid (hoog-shelf)")]
        for i, name in enumerate(names):
            head = QHBoxLayout()
            head.addWidget(QLabel(f"<span style='color:{T.BAND_COLORS[i]}; font-size:14pt;'>●</span>&nbsp; "
                                  f"<b>{i + 1}. {name}</b>"))
            head.addStretch()
            head.addWidget(self._check(f"eq_bands.{i}.enabled", tr("aan")))
            w = QWidget()
            w.setLayout(head)
            m.add(w)
            lo, hi = [(40, 600), (120, 1500), (700, 8000), (2000, 16000)][i]
            m.add(self._slider(f"eq_bands.{i}.freq", tr("Frequentie"), lo, hi, 1, 0, "Hz", log=True))
            m.add(self._slider(f"eq_bands.{i}.gain", tr("Versterking"), -18, 18, 0.5, 1, "dB"))
            m.add(self._slider(f"eq_bands.{i}.q", tr("Q (breedte)"), 0.3, 6, 0.05, 2, ""))
        v.addWidget(m)

        m = self._module(6, tr("Dynamiek"), tr("Piekbegrenzer → compressor → leveler"))
        m.add(self._check("limiter_enabled", tr("Piekbegrenzer — temt knallen vóór de compressor")))
        m.add(self._slider("limiter_ceiling_db", tr("Plafond"), -24, 0, 0.5, 1, "dBFS"))
        m.add(divider())
        m.add(self._check("comp_enabled", tr("Compressor")))
        m.add(self._slider("comp_threshold_db", tr("Drempel"), -50, 0, 0.5, 1, "dB"))
        m.add(self._slider("comp_ratio", tr("Ratio"), 1, 20, 0.1, 1, ": 1"))
        m.add(self._slider("comp_attack_ms", tr("Attack"), 0.1, 200, 0.5, 1, "ms", log=True))
        m.add(self._slider("comp_release_ms", tr("Release"), 10, 2000, 5, 0, "ms", log=True))
        m.add(self._slider("comp_knee_db", tr("Knie"), 0, 18, 0.5, 1, "dB"))
        m.add(divider())
        m.add(self._row(tr("Leveler"), self._combo("leveler_mode", self._leveler_items())))
        m.add(self._slider("leveler_strength", tr("Sterkte"), 0, 100, 1, 0, "%",
                           tip=tr("Hoe sterk zachte en luide stemmen naar elkaar toe worden getrokken.")))
        m.add(self._slider("leveler_threshold_db", tr("Niet ophalen onder"), -80, -20, 0.5, 1, "dB",
                           tip=tr("Stukken zachter dan dit (ruis in stiltes) worden niet opgepompt.")))
        v.addWidget(m)

        m = self._module(7, tr("Kleur"), tr("De-esser en harmonische exciter"))
        m.add(self._check("deesser_enabled", tr("De-esser — tempert scherpe s-klanken")))
        m.add(self._slider("deesser_intensity", tr("Intensiteit"), 0, 1, 0.05, 2, ""))
        m.add(self._check("exciter_enabled", tr("Exciter — voegt kunstmatige helderheid toe")))
        m.add(self._slider("exciter_amount", tr("Hoeveelheid"), 0.1, 6, 0.1, 1, ""))
        m.add(self._slider("exciter_freq", tr("Vanaf"), 2000, 12000, 10, 0, "Hz", log=True,
                           tip=tr("Bij telefoonkwaliteit (8 kHz) rond 2500 Hz: maakt boventonen boven 4 kHz aan.")))
        v.addWidget(m)

        m = self._module(8, tr("Mastering"), tr("Laatste afwerking: klankkleur, meerbands-compressie en warmte"),
                         "master_enabled")
        m.add(self._slider("master_tilt_db", tr("Klankkleur"), -6, 6, 0.5, 1, "dB",
                           tip=tr("Kantelt het hele spectrum rond 1 kHz: negatief = warmer (meer laag), "
                                  "positief = helderder (meer hoog).")))
        m.add(self._slider("master_multiband", tr("Meerbands"), 0, 100, 1, 0, "%",
                           tip=tr("Comprimeert laag (< 250 Hz), midden en hoog (> 4 kHz) apart, zodat de klank "
                                  "gelijkmatiger en 'af' klinkt zonder te pompen.")))
        m.add(self._slider("master_warmth", tr("Warmte"), 0, 100, 1, 0, "%",
                           tip=tr("Zachte verzadiging zoals bij analoge apparatuur: voller geluid. Met mate gebruiken.")))
        v.addWidget(m)

        m = self._module(9, tr("Eindluidheid"), tr("EBU R128-normalisatie in twee passes"), "loudness_enabled")
        self.cmb_platform = QComboBox()
        for name in LOUDNESS_TARGETS:
            lufs, tp = LOUDNESS_TARGETS[name]
            self.cmb_platform.addItem(f"{tr(name)}  ({lufs:g} LUFS, {tp:g} dBTP)", name)
        self.cmb_platform.addItem(tr("Eigen waarde"), "custom")
        self.cmb_platform.setToolTip(tr("Elk platform speelt op een vaste luidheid af: zo klinkt je video daar niet "
                                        "zachter of harder dan de rest."))
        self.cmb_platform.activated.connect(lambda _: self.set_loudness(self.cmb_platform.currentData()))
        m.add(self._row(tr("Platform"), self.cmb_platform))
        m.add(self._slider("target_lufs", tr("Doelluidheid"), -30, -9, 0.5, 1, "LUFS"))
        m.add(self._slider("true_peak_db", tr("True peak max"), -6, 0, 0.1, 1, "dBTP"))
        v.addWidget(m)
        v.addStretch()
        ov.addWidget(self._scroll(inner), 1)
        return outer

    @staticmethod
    def _denoise_items():
        return [("off", tr("Uit")), ("fft", tr("Spectraal (FFT)")), ("rnn", tr("Neuraal (RNNoise)")),
                ("rnn+fft", tr("Neuraal + spectraal"))]

    @staticmethod
    def _leveler_items():
        return [("off", tr("Uit")), ("dynaudnorm", tr("Dynamisch (natuurlijk)")),
                ("speechnorm", tr("Spraaknormalisatie (agressief)"))]

    @staticmethod
    def _platform_items():
        return [(name, tr(name)) for name in LOUDNESS_TARGETS]

    # --- Export
    def _tab_export(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(6, 8, 8, 8)
        v.setSpacing(10)
        card, cv = self._card(tr("Uitvoerbestand"))
        row = QHBoxLayout()
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText(tr("Wordt automatisch ingevuld bij openen"))
        row.addWidget(self.out_edit, 1)
        b = QPushButton("…")
        b.setFixedWidth(40)
        b.clicked.connect(self.choose_output)
        row.addWidget(b)
        cv.addLayout(row)
        cv.addWidget(label(tr("Het videobeeld wordt ongewijzigd gekopieerd (geen kwaliteitsverlies, razendsnel). "
                              "Alleen het geluid wordt opnieuw opgebouwd."), "Faint", wrap=True))
        v.addWidget(card)

        card, cv = self._card(tr("Video-uitvoer"))
        self.lbl_export_cuts = label(tr("Niets weggeknipt: het beeld wordt ongewijzigd gekopieerd."), "Dim", wrap=True)
        cv.addWidget(self.lbl_export_cuts)
        cv.addWidget(self._row(tr("Codec"), self._combo("video_codec", [("h264", tr("H.264 (werkt overal)")),
                                                                         ("hevc", tr("H.265 / HEVC (kleiner bestand)"))])))
        cv.addWidget(self._row(tr("Kwaliteit"), self._combo("video_quality", [(17, tr("Zeer hoog (groot bestand)")),
                                                                               (20, tr("Hoog (aanbevolen)")),
                                                                               (23, tr("Normaal")),
                                                                               (26, tr("Compact"))])))
        v.addWidget(card)

        card, cv = self._card(tr("Audio-uitvoer"))
        cv.addWidget(self._row(tr("Samplefrequentie"), self._combo("sample_rate", self._rate_items())))
        cv.addWidget(self._row(tr("Kanalen"), self._combo("output_channels", self._channel_items())))
        cv.addWidget(self._row(tr("Bitrate (AAC)"), self._combo("audio_bitrate_k", self._bitrate_items())))
        v.addWidget(card)

        card, cv = self._card(tr("Transcriptie (Whisper)"))
        self.chk_ts = QCheckBox(tr("Ondertitels en tekstbestand maken"))
        self.chk_ts.toggled.connect(lambda on: (setattr(self.ts, "enabled", on), self._sync_menu()))
        cv.addWidget(self.chk_ts)
        self.cmb_model = QComboBox()
        for d, t in WHISPER_MODELS:
            self.cmb_model.addItem(tr(t), d)
        self.cmb_model.currentIndexChanged.connect(
            lambda _: (setattr(self.ts, "model", self.cmb_model.currentData()), self._sync_menu()))
        cv.addWidget(self._row(tr("Model"), self.cmb_model))
        self.cmb_lang = QComboBox()
        for d in LANGUAGES:
            self.cmb_lang.addItem(tr(LANGUAGE_NAMES[d]), d)
        self.cmb_lang.currentIndexChanged.connect(
            lambda _: (setattr(self.ts, "language", self.cmb_lang.currentData()), self._sync_menu()))
        cv.addWidget(self._row(tr("Taal"), self.cmb_lang))
        self.chk_tstamp = QCheckBox(tr("Tijdstempels in tekstbestand"))
        self.chk_tstamp.toggled.connect(lambda on: setattr(self.ts, "timestamps", on))
        self.chk_srt = QCheckBox(tr("SRT-ondertitelbestand"))
        self.chk_srt.toggled.connect(lambda on: setattr(self.ts, "srt", on))
        cv.addWidget(self.chk_tstamp)
        cv.addWidget(self.chk_srt)
        cv.addWidget(label(tr("Het model wordt de eerste keer gedownload. Bij slechte opnames is de taal soms moeilijk "
                              "te herkennen: kies dan de juiste taal handmatig."), "Faint", wrap=True))
        v.addWidget(card)
        self._load_ts_controls()

        self.btn_export2 = QPushButton(tr("Exporteren"))
        self.btn_export2.setProperty("variant", "primary")
        self.btn_export2.setMinimumHeight(40)
        self.btn_export2.clicked.connect(self.start_export)
        v.addWidget(self.btn_export2)
        self.lbl_export = label("", "Dim", wrap=True)
        v.addWidget(self.lbl_export)
        self.btn_open_folder = QPushButton(tr("Map openen"))
        self.btn_open_folder.setVisible(False)
        self.btn_open_folder.clicked.connect(self._open_output_folder)
        v.addWidget(self.btn_open_folder)
        v.addStretch()
        return self._scroll(inner)

    @staticmethod
    def _rate_items():
        return [(48000, tr("48 kHz (video-standaard)")), (44100, tr("44,1 kHz"))]

    @staticmethod
    def _channel_items():
        return [("mono", tr("Mono")), ("stereo", tr("Stereo (dubbel mono)"))]

    @staticmethod
    def _bitrate_items():
        return [(k, f"{k} kbit/s") for k in (96, 128, 160, 192, 256, 320)]

    def _load_ts_controls(self):
        for w in (self.chk_ts, self.cmb_model, self.cmb_lang, self.chk_tstamp, self.chk_srt):
            w.blockSignals(True)
        self.chk_ts.setChecked(self.ts.enabled)
        for combo, val in ((self.cmb_model, self.ts.model), (self.cmb_lang, self.ts.language)):
            combo.setCurrentIndex(max(combo.findData(val), 0))
        self.chk_tstamp.setChecked(self.ts.timestamps)
        self.chk_srt.setChecked(self.ts.srt)
        for w in (self.chk_ts, self.cmb_model, self.cmb_lang, self.chk_tstamp, self.chk_srt):
            w.blockSignals(False)

    # --- Batch
    def _tab_batch(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 8, 8, 8)
        v.setSpacing(10)
        v.addWidget(label(tr("Verwerk een hele map in één keer. Elk bestand krijgt zijn eigen analyse, dus ook "
                             "zachte en luide opnames komen goed uit."), "Dim", wrap=True))
        row = QHBoxLayout()
        for txt, fn in ((tr("+ Bestanden"), self.batch_add_files), (tr("+ Map"), self.batch_add_folder)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        b = QPushButton(tr("Wissen"))
        b.setProperty("variant", "ghost")
        b.clicked.connect(self.batch_clear)
        row.addWidget(b)
        v.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("BESTAND"), tr("STATUS"), tr("VOORTGANG")])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 110)
        v.addWidget(self.table, 1)

        card, cv = self._card(tr("Werkwijze"))
        self.rb_auto = QRadioButton(tr("Volledig automatisch per bestand (aanbevolen)"))
        self.rb_mine = QRadioButton(tr("Mijn huidige klankinstellingen, niveau per bestand aangepast"))
        self.rb_auto.setChecked(True)
        cv.addWidget(self.rb_auto)
        cv.addWidget(self.rb_mine)
        self.chk_batch_ai = QCheckBox(tr("Met AI-afstemming per bestand (± 1 minuut extra per bestand)"))
        self.chk_batch_ai.setEnabled(quality.available())
        cv.addWidget(self.chk_batch_ai)
        self.cmb_dest = QComboBox()
        self.cmb_dest.addItem(tr("Submap 'verbeterd' naast de originelen"), "sub")
        self.cmb_dest.addItem(tr("Naast de originelen (…_verbeterd)"), "same")
        self.cmb_dest.addItem(tr("Kies een map…"), "pick")
        self.batch_dir = None
        self.cmb_dest.activated.connect(self._batch_dest_changed)
        cv.addWidget(self._row(tr("Opslaan in"), self.cmb_dest))
        self.chk_skip = QCheckBox(tr("Bestaande uitvoerbestanden overslaan"))
        self.chk_skip.setChecked(True)
        cv.addWidget(self.chk_skip)
        cv.addWidget(label(tr("Transcriptie volgt de instellingen op het tabblad Export."), "Faint"))
        v.addWidget(card)
        row = QHBoxLayout()
        self.batch_bar = QProgressBar()
        self.batch_bar.setRange(0, 1000)
        row.addWidget(self.batch_bar, 1)
        self.btn_batch = QPushButton(tr("Batch starten"))
        self.btn_batch.setProperty("variant", "primary")
        self.btn_batch.clicked.connect(self.toggle_batch)
        row.addWidget(self.btn_batch)
        v.addLayout(row)
        return w

    def _tab_log(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 8, 8, 8)
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("Log")
        self.log_box.setReadOnly(True)
        self.log_box.setFont(T.mono_font(8.5))
        self.log_box.setMaximumBlockCount(5000)
        v.addWidget(self.log_box, 1)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton(tr("Filterketen kopiëren"))
        b.setToolTip(tr("De huidige FFmpeg-filterketen naar het klembord kopiëren"))
        b.clicked.connect(self.copy_chain)
        row.addWidget(b)
        b = QPushButton(tr("Wissen"))
        b.setProperty("variant", "ghost")
        b.clicked.connect(self.log_box.clear)
        row.addWidget(b)
        v.addLayout(row)
        return w

    def _build_statusbar(self):
        bar = QFrame()
        bar.setObjectName("StatusBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(18, 7, 18, 7)
        h.setSpacing(12)
        self.lbl_stage = label(tr("Klaar"), "Dim")
        h.addWidget(self.lbl_stage)
        self.pbar = QProgressBar()
        self.pbar.setRange(0, 1000)
        self.pbar.setFixedWidth(280)
        self.pbar.setVisible(False)
        h.addWidget(self.pbar)
        self.btn_cancel = QPushButton(tr("Annuleren"))
        self.btn_cancel.setProperty("variant", "ghost")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel_task)
        h.addWidget(self.btn_cancel)
        h.addStretch()
        parts = ["FFmpeg ✓" if engine.ffmpeg_available() else tr("FFmpeg ontbreekt")]
        if engine.rnn_models_available():
            parts.append("RNNoise ✓")
        if quality.available():
            parts.append("DNSMOS ✓")
        h.addWidget(label("  ·  ".join(parts), "Faint"))
        h.addWidget(label(f"v{__version__}", "Faint"))
        return bar

    # ---------------------------------------------------------- menu bar

    def _act(self, menu, text, slot, shortcut=None, tip=None):
        a = menu.addAction(text)
        a.triggered.connect(lambda _=False: slot())
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(tip)
        return a

    def _check_act(self, menu, text, kind, target, shortcut=None):
        """Checkable menu item, bound to a setting ('path') or a widget ('widget')."""
        a = menu.addAction(text)
        a.setCheckable(True)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if kind == "path":
            a.toggled.connect(lambda on, p=target: self._menu_set(p, on))
        else:
            a.toggled.connect(lambda on, w=target: w.setChecked(on))
        self.menu_bindings.append((a, kind, target, None))
        return a

    def _radio_menu(self, parent, title, kind, target, items):
        """Submenu with radio items, bound to a setting, a combo box or a function."""
        m = parent.addMenu(title)
        grp = QActionGroup(m)
        grp.setExclusive(True)
        for value, text in items:
            a = m.addAction(text)
            a.setCheckable(True)
            grp.addAction(a)
            if kind == "path":
                a.triggered.connect(lambda _=False, p=target, v=value: self._menu_set(p, v))
            elif kind == "combo":
                a.triggered.connect(lambda _=False, c=target, v=value: c.setCurrentIndex(c.findData(v)))
            else:
                a.triggered.connect(lambda _=False, fn=target, v=value: fn(v))
            self.menu_bindings.append((a, f"radio_{kind}", target, value))
        return m

    def _build_menu(self):
        mb = self.menuBar()
        mb.clear()

        m = mb.addMenu(tr("&Bestand"))
        self._act(m, tr("Nieuw project…"), self.new_project, "Ctrl+N")
        self._act(m, tr("Project openen…"), self.open_project_dialog, "Ctrl+Shift+O")
        self._act(m, tr("Project opslaan"), self.save_project, "Ctrl+S")
        self._act(m, tr("Project opslaan als…"), lambda: self.save_project(save_as=True), "Ctrl+Shift+S")
        m.addSeparator()
        self._act(m, tr("Openen…"), self.choose_file, "Ctrl+O")
        self.recent_menu = m.addMenu(tr("Recent geopend"))
        self._fill_recent()
        m.addSeparator()
        self._act(m, tr("Bestanden aan batch toevoegen…"), lambda: (self.tabs.setCurrentIndex(TAB_BATCH),
                                                                     self.batch_add_files()))
        self._act(m, tr("Map aan batch toevoegen…"), lambda: (self.tabs.setCurrentIndex(TAB_BATCH),
                                                               self.batch_add_folder()))
        m.addSeparator()
        self._act(m, tr("Exporteren…"), self.start_export, "Ctrl+E")
        self._act(m, tr("Uitvoermap openen"), self._open_output_folder)
        m.addSeparator()
        self._act(m, tr("Afsluiten"), self.close, "Ctrl+Q")

        m = mb.addMenu(tr("&Analyse"))
        self._act(m, tr("Opnieuw analyseren"), self.start_analysis, "Ctrl+R")
        self._act(m, "✦  " + tr("AI-afstemming starten"), self.start_tune, "Ctrl+Shift+R")
        self._check_act(m, tr("AI-afstemming automatisch na analyse"), "widget", self.chk_auto_ai)
        m.addSeparator()
        self._act(m, tr("Aanbevolen instellingen toepassen"), lambda: self.apply_preset("auto"))

        m = mb.addMenu(tr("A&udio"))
        self.preset_menu = m.addMenu(tr("Preset"))
        self._fill_preset_menu()
        m.addSeparator()
        self._radio_menu(m, tr("Ruisonderdrukking"), "path", "denoise_mode", self._denoise_items())
        self._radio_menu(m, tr("Leveler"), "path", "leveler_mode", self._leveler_items())
        self._radio_menu(m, tr("Eindluidheid"), "fn", self.set_loudness,
                         self._platform_items() + [(None, tr("Uit"))])
        m.addSeparator()
        for path, text in (("mono", tr("Mono")), ("highpass_enabled", tr("Laagafsnijding")),
                           ("noise_print", tr("Ruisprofiel leren")), ("master_enabled", tr("Mastering")),
                           ("hum_enabled", tr("Netbrom verwijderen")), ("eq_enabled", tr("Equalizer")),
                           ("limiter_enabled", tr("Piekbegrenzer")), ("comp_enabled", tr("Compressor")),
                           ("gate_enabled", tr("Expander tussen zinnen")), ("deesser_enabled", tr("De-esser")),
                           ("exciter_enabled", tr("Exciter"))):
            self._check_act(m, text, "path", path)
        m.addSeparator()
        self._act(m, tr("Preset opslaan…"), self.save_user_preset)
        self._act(m, tr("Filterketen kopiëren"), self.copy_chain)

        m = mb.addMenu(tr("A&fspelen"))
        self._act(m, tr("Afspelen / pauzeren"), self.toggle_play, "Space")
        self._radio_menu(m, tr("Luisteren naar"), "fn", self.set_ab, [(0, tr("A · Origineel")), (1, tr("B · Verbeterd"))])
        for a in self.menu_bindings[-2:]:
            a[0].setShortcut(QKeySequence("A" if a[3] == 0 else "B"))
        m.addSeparator()
        self._check_act(m, tr("Volume-gematcht A/B"), "widget", self.chk_match)
        self._check_act(m, tr("Ruis-monitor (hoor wat er verwijderd wordt)"), "widget", self.chk_monitor)
        self._check_act(m, tr("Live preview"), "widget", self.chk_live)
        self._radio_menu(m, tr("Previewlengte"), "combo", self.cmb_len, [(s, f"{s} s") for s in (10, 15, 30, 60)])
        self._act(m, tr("Preview opnieuw renderen"), self.render_preview, "F5")

        m = mb.addMenu(tr("&Uitvoer"))
        self._check_act(m, tr("Transcriptie maken"), "widget", self.chk_ts)
        self._radio_menu(m, tr("Whisper-model"), "combo", self.cmb_model, [(d, tr(t)) for d, t in WHISPER_MODELS])
        self._radio_menu(m, tr("Taal van de spraak"), "combo", self.cmb_lang,
                         [(d, tr(LANGUAGE_NAMES[d])) for d in LANGUAGES])
        m.addSeparator()
        self._radio_menu(m, tr("Kanalen"), "path", "output_channels", self._channel_items())
        self._radio_menu(m, tr("Bitrate (AAC)"), "path", "audio_bitrate_k", self._bitrate_items())
        self._radio_menu(m, tr("Samplefrequentie"), "path", "sample_rate", self._rate_items())

        m = mb.addMenu(tr("&Knippen"))
        self.edit_actions = []
        for text, fn, key, sc in ((tr("Begin van selectie"), self.edit_set_in, "in", "I"),
                                  (tr("Eind van selectie"), self.edit_set_out, "out", "O"),
                                  (tr("Selectie eruit knippen"), self.edit_cut_selection, "cut", "Delete"),
                                  (tr("Alleen selectie houden"), self.edit_keep_selection, "keep", None),
                                  (tr("Lange stiltes wegknippen"), self.edit_remove_pauses, "pauses", None),
                                  (None, None, None, None),
                                  (tr("Ongedaan maken"), self.edit_undo, "undo", "Ctrl+Z"),
                                  (tr("Opnieuw"), self.edit_redo, "redo", "Ctrl+Shift+Z"),
                                  (tr("Alle knippen weghalen"), self.edit_clear, "clear", None),
                                  (None, None, None, None),
                                  (tr("Eén beeld terug"), lambda: self.video_step(-1), "step", "Left"),
                                  (tr("Eén beeld vooruit"), lambda: self.video_step(1), "step", "Right"),
                                  (tr("Naar het begin"), lambda: self.video_seek(0.0), "step", "Home")):
            if text is None:
                m.addSeparator()
                continue
            self.edit_actions.append((self._act(m, text, fn, sc), key))

        m = mb.addMenu(tr("Bee&ld"))
        self._act(m, tr("Geluid"), lambda: self.set_stage_page(0), "F2")
        self._act(m, tr("Video bewerken"), lambda: self.set_stage_page(1), "F3")
        self._act(m, tr("Opnemen"), lambda: self.set_stage_page(2), "F4")
        m.addSeparator()
        a = m.addAction(tr("Lichte modus (voor tragere computers)"))
        a.setCheckable(True)
        a.setChecked(self.light_mode)
        a.setToolTip(tr("Zet de AI-kwaliteitsmeting en AI-afstemming uit: scheelt tot 1 GB geheugen en veel rekentijd."))
        a.toggled.connect(self.set_light_mode)
        m.addSeparator()
        for i, name in enumerate((tr("Diagnose"), tr("Keten"), tr("Export"), tr("Batch"), tr("Log"))):
            self._act(m, name, lambda i=i: self.tabs.setCurrentIndex(i), f"Ctrl+{i + 1}")
        m.addSeparator()
        lm = self._radio_menu(m, "Taal / Language", "fn", self.change_language, list(i18n.refresh().items()))
        lm.addSeparator()
        self._act(lm, tr("Taal installeren…"), self.install_language)
        self._act(lm, tr("Taal verwijderen…"), self.remove_language)

        m = mb.addMenu(tr("&Help"))
        self._act(m, tr("Sneltoetsen"), self.show_shortcuts, "F1")
        self._act(m, tr("Systeemcontrole…"), lambda: self.show_system_check(force=True))
        self._act(m, tr("Handleiding (README)"), self.open_readme)
        self._act(m, tr("Release notes"), self.show_release_notes)
        m.addSeparator()
        self._act(m, tr("Over ViAuTu Studio"), self.show_about)
        self._sync_menu()

    def _menu_set(self, path, value):
        if self.applying:
            return
        set_path(self.settings, path, value)
        self._refresh_controls()
        self.on_settings_changed("ui")

    def _sync_menu(self):
        for a, kind, target, value in getattr(self, "menu_bindings", []):
            a.blockSignals(True)
            if kind == "path":
                a.setChecked(bool(get_path(self.settings, target)))
            elif kind == "widget":
                a.setChecked(target.isChecked())
            elif kind == "radio_path":
                a.setChecked(get_path(self.settings, target) == value)
            elif kind == "radio_combo":
                a.setChecked(target.currentData() == value)
            elif kind == "radio_fn":
                if target == self.set_loudness:
                    a.setChecked(self._current_platform() == value)
                elif target == self.set_ab:
                    a.setChecked(self.player.active == value)
                elif target == self.change_language:
                    a.setChecked(i18n.language() == value)
            a.blockSignals(False)

    def _fill_recent(self):
        self.recent_menu.clear()
        files = [f for f in self.recent if os.path.isfile(f)]
        for f in files[:8]:
            self._act(self.recent_menu, Path(f).name.replace("&", "&&"), lambda f=f: self.open_file(f), tip=f)
        if not files:
            a = self.recent_menu.addAction(tr("(leeg)"))
            a.setEnabled(False)

    def _fill_preset_menu(self):
        self.preset_menu.clear()
        self._act(self.preset_menu, "✦  " + tr("Automatisch (analyse)"), lambda: self.apply_preset("auto"))
        self.preset_menu.addSeparator()
        for name in PRESETS:
            self._act(self.preset_menu, tr(name).replace("&", "&&"), lambda n=name: self.apply_preset(f"preset:{n}"))
        if self.user_presets:
            self.preset_menu.addSeparator()
            for name in self.user_presets:
                self._act(self.preset_menu, f"★  {name}".replace("&", "&&"),
                          lambda n=name: self.apply_preset(f"user:{n}"))

    # ---------------------------------------------------------- language

    def change_language(self, code):
        if code == i18n.language():
            return
        if self._busy() or (self.batch_worker and self.batch_worker.isRunning()):
            QMessageBox.information(self, "Taal / Language", tr("Wacht tot de huidige taak klaar is."))
            self._sync_menu()
            return
        i18n.set_language(code)
        self.qs.setValue("language", code)
        self._rebuild_ui()

    def _rebuild_ui(self):
        """Rebuilds the whole interface in the new language and restores all state."""
        self._save_state()
        keep = {
            "log": self.log_box.toPlainText(),
            "out": self.out_edit.text(),
            "tab": self.tabs.currentIndex(),
            "preview": (self.wave.preview_start, self.wave.preview_len),
            "batch": [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in range(self.table.rowCount())],
            "preset": self.cmb_preset.currentData(),
            "stage": self.lbl_preview.text(),
            "page": self.stage_stack.currentIndex(),
            "view": (self.spectrum.view_lo, self.spectrum.view_hi),
        }
        old = self.takeCentralWidget()
        old.deleteLater()
        self._build_all()
        self.log_box.setPlainText(keep["log"])
        self.out_edit.setText(keep["out"])
        self.tabs.setCurrentIndex(keep["tab"])
        if keep["batch"]:
            self.batch_add(keep["batch"], quiet=True)
        if self.file_info:
            self._show_file_info(self.file_info)
        if self.analysis:
            _, self.findings = recommend(self.analysis)
            self._show_analysis(*keep["preview"])
        if keep["preset"] in ("ai", "custom"):
            self._set_preset_label(keep["preset"])
        elif keep["preset"]:
            self._set_preset_label(keep["preset"])
        if self.tune_report:
            self._show_tune_report()
        if self.last_metrics:
            self._on_preview_metrics(*self.last_metrics)
        self.spectrum.set_view(*keep["view"])
        if self.thumb_pixmap is not None:
            self.timeline.set_thumbs(self.thumb_pixmap)
        self._apply_cuts()
        self.set_stage_page(keep["page"])
        self._update_title()
        self.lbl_stage.setText(tr("Taal gewijzigd"))

    # ---------------------------------------------------------- settings <-> controls

    def _ui_set(self, path, value):
        if self.applying:
            return
        set_path(self.settings, path, value)
        self._sync_menu()
        self.on_settings_changed("ui")

    def _refresh_controls(self):
        self.applying = True
        try:
            for widget, path, kind in self.bindings:
                val = get_path(self.settings, path)
                if kind == "slider":
                    widget.setValue(float(val))
                elif kind == "check":
                    widget.blockSignals(True)
                    widget.setChecked(bool(val))
                    widget.blockSignals(False)
                elif kind == "combo":
                    widget.blockSignals(True)
                    i = widget.findData(val)
                    if i >= 0:
                        widget.setCurrentIndex(i)
                    widget.blockSignals(False)
                elif kind == "module":
                    widget.set_active(bool(val))
        finally:
            self.applying = False
        if hasattr(self, "cmb_platform"):
            self.cmb_platform.blockSignals(True)
            self.cmb_platform.setCurrentIndex(max(self.cmb_platform.findData(self._current_platform() or "custom"), 0))
            self.cmb_platform.blockSignals(False)
        if hasattr(self, "lbl_noise_print"):
            s = self.settings
            if s.noise_sample_len >= 0.3:
                txt = tr("Pauze gebruikt: {a} – {b} ({d} s).").format(
                    a=fmt_time_ms(s.noise_sample_start), b=fmt_time_ms(s.noise_sample_start + s.noise_sample_len),
                    d=f"{s.noise_sample_len:.1f}")
                if not engine.noise_print_active(s):
                    txt += " " + tr("Werkt alleen met spectrale ruisonderdrukking (FFT of neuraal + spectraal).")
            else:
                txt = tr("Geen geschikte pauze gevonden: de ruis wordt geschat in plaats van gemeten.")
            self.lbl_noise_print.setText(txt)
        self._sync_menu()

    def _mark_dirty(self):
        if self.project and not self.project_dirty:
            self.project_dirty = True
            self._update_title()

    def _update_title(self):
        if self.project:
            self.setWindowTitle(f"{self.project['name']}{' •' if self.project_dirty else ''} — ViAuTu Studio")
            self.lbl_project.setText("▤  " + self.project["name"] + (" •" if self.project_dirty else ""))
            self.lbl_project.setVisible(True)
        else:
            self.setWindowTitle("ViAuTu Studio")
            self.lbl_project.setVisible(False)

    def on_settings_changed(self, source):
        if source == "graph":
            self._refresh_controls()
        self.spectrum.update()
        if source != "preset":
            self._mark_custom()
        if self.input_path:
            self._mark_dirty()
        if source != "graph":
            self.schedule_preview()

    def set_loudness(self, platform):
        """platform: a LOUDNESS_TARGETS key, "custom" (keep the values) or None (loudness off)."""
        if platform is None:
            self.settings.loudness_enabled = False
        else:
            self.settings.loudness_enabled = True
            if platform in LOUDNESS_TARGETS:
                self.settings.target_lufs, self.settings.true_peak_db = LOUDNESS_TARGETS[platform]
        self._refresh_controls()
        self.on_settings_changed("ui")

    def _current_platform(self):
        s = self.settings
        if not s.loudness_enabled:
            return None
        for name, (lufs, tp) in LOUDNESS_TARGETS.items():
            if abs(s.target_lufs - lufs) < 0.05 and abs(s.true_peak_db - tp) < 0.05:
                return name
        return "custom"

    def copy_chain(self):
        QApplication.clipboard().setText(engine.chain_string(self.settings))
        self.log(tr("Filterketen gekopieerd naar klembord."))
        self.lbl_stage.setText(tr("Filterketen gekopieerd naar klembord."))

    # ---------------------------------------------------------- presets

    def _fill_presets(self, select=None):
        c = self.cmb_preset
        c.blockSignals(True)
        c.clear()
        c.addItem("✦  " + tr("Automatisch (analyse)"), "auto")
        for name in PRESETS:
            c.addItem(tr(name), f"preset:{name}")
        for name in self.user_presets:
            c.addItem(f"★  {name}", f"user:{name}")
        c.blockSignals(False)
        if select:
            self._set_preset_label(select)

    def _set_preset_label(self, data):
        labels = {"custom": tr("Aangepast"), "ai": "✦  " + tr("AI-afgestemd")}
        c = self.cmb_preset
        c.blockSignals(True)
        i = c.findData(data)
        if i < 0 and data in labels:
            c.addItem(labels[data], data)
            i = c.count() - 1
        if i >= 0:
            c.setCurrentIndex(i)
        c.blockSignals(False)

    def _mark_custom(self):
        if self.cmb_preset.currentData() != "custom":
            self._set_preset_label("custom")

    def apply_preset(self, data):
        keep_export = (self.settings.sample_rate, self.settings.output_channels, self.settings.audio_bitrate_k)
        if data == "auto":
            if not self.recommended:
                QMessageBox.information(self, tr("Nog geen analyse"),
                                        tr("Open eerst een video; de analyse bepaalt dan de instellingen."))
                return
            s = self.recommended.copy()
        elif data and data.startswith("preset:") and data.split(":", 1)[1] in PRESETS:
            s = PRESETS[data.split(":", 1)[1]]()
            if self.recommended:
                s = adapt_levels(s, self.recommended)
        elif data and data.startswith("user:"):
            s = ChainSettings.from_dict(self.user_presets.get(data.split(":", 1)[1], {}))
            if self.recommended:
                s = adapt_levels(s, self.recommended)
        else:
            return
        s.sample_rate, s.output_channels, s.audio_bitrate_k = keep_export
        self.set_settings(s)
        self._set_preset_label(data)
        self.qs.setValue("preset", data)

    def set_settings(self, s):
        self.settings = s
        self.spectrum.set_settings(s)
        self._refresh_controls()
        self.on_settings_changed("preset")

    def save_user_preset(self):
        name, ok = QInputDialog.getText(self, tr("Preset opslaan"), tr("Naam van de preset:"))
        if ok and name.strip():
            self.user_presets[name.strip()] = self.settings.to_dict()
            self._fill_presets(select=f"user:{name.strip()}")
            self._fill_preset_menu()
            self._save_state()

    def delete_user_preset(self):
        data = self.cmb_preset.currentData() or ""
        if not data.startswith("user:"):
            QMessageBox.information(self, tr("Preset verwijderen"),
                                    tr("Kies eerst een eigen preset (★) om te verwijderen."))
            return
        self.user_presets.pop(data.split(":", 1)[1], None)
        self._fill_presets(select="custom")
        self._fill_preset_menu()
        self._save_state()

    # ---------------------------------------------------------- files

    def choose_file(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Video openen"), self.qs.value("last_dir", ""), file_filter())
        if f:
            self.open_file(f)

    def open_file(self, path):
        path = str(Path(path).resolve())
        if path.lower().endswith(PROJECT_EXT):
            self.open_project(path)
            return
        if self._busy():
            QMessageBox.information(self, tr("Bezig"), tr("Wacht tot de huidige taak klaar is."))
            return
        if not engine.ffmpeg_available():
            QMessageBox.critical(self, tr("FFmpeg ontbreekt"), tr("FFmpeg is niet gevonden in PATH."))
            return
        try:
            info = engine.probe(path)
        except Exception as e:
            QMessageBox.warning(self, tr("Kan bestand niet openen"), str(e))
            return
        if not info["has_audio"]:
            QMessageBox.warning(self, tr("Geen audio"), tr("Dit bestand bevat geen audiospoor."))
            return
        self.player.stop()
        self.player.loaded = False
        self.input_path = path
        self.file_info = info
        self.recent = [path] + [f for f in self.recent if f != path][:9]
        self._fill_recent()
        self.qs.setValue("last_dir", str(Path(path).parent))
        self.out_edit.setText(engine.default_output_path(path))
        self._show_file_info(info)
        self.analysis = self.recommended = self.tune_report = self.last_metrics = None
        self.cuts, self.cut_undo, self.cut_redo = [], [], []
        self.light_mode = self.qs.value("light_mode", False, type=bool)
        self.thumb_pixmap = None
        self.timeline.set_media(0, None, [])
        self.timeline.set_thumbs(None)
        self.video.pause()
        if info["has_video"]:
            self.video.load(path)
        self._apply_cuts()
        if self.stage_stack.currentIndex() == 1:
            self._ensure_thumbs()
        self._clear_layout(self.tune_box)
        self.wave.clear()
        self.wave.placeholder = tr("Analyseren…")
        self.spectrum.set_analysis(None)
        for t in self.tiles:
            t.set_values()
        self.lbl_export.setText("")
        self.btn_open_folder.setVisible(False)
        self.log(tr("Geopend: {path}").format(path=path))
        self.start_analysis()

    def _show_file_info(self, info):
        self.lbl_file.setText(Path(info["path"]).name)
        self.lbl_file.setToolTip(info["path"])
        chips = [fmt_time(info["duration"])]
        if info["has_video"]:
            chips.append(f"{info['video_codec']} {info['width']}×{info['height']}")
        chips.append(f"{info['audio_codec']} {info['sample_rate'] / 1000:g} kHz")
        chips.append({1: "mono", 2: "stereo"}.get(info["channels"], tr("{n} kan.").format(n=info["channels"])))
        if info["audio_bitrate"]:
            chips.append(f"{info['audio_bitrate'] // 1000} kbit/s")
        for c, text in zip(self.chips, chips + [""] * 5):
            c.setText(text)
            c.setVisible(bool(text))
        self._clear_layout(self.src_grid)
        rows = [(tr("Bestand"), Path(info["path"]).name),
                (tr("Duur"), fmt_time(info["duration"])),
                (tr("Video"), f"{info['video_codec']} · {info['width']}×{info['height']}" if info["has_video"]
                 else tr("geen")),
                (tr("Audio"), f"{info['audio_codec']} · {info['sample_rate']} Hz · "
                              + tr("{n} kan.").format(n=info["channels"])),
                (tr("Bitrate"), f"{info['audio_bitrate'] // 1000} kbit/s" if info["audio_bitrate"] else tr("onbekend"))]
        for r, (k, val) in enumerate(rows):
            self.src_grid.addWidget(label(k, "Dim"), r, 0)
            lv = label(val)
            lv.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.src_grid.addWidget(lv, r, 1)
        self.src_grid.setColumnStretch(1, 1)

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()          # hide now; deleteLater only runs in the event loop
                item.widget().deleteLater()
            elif item.layout():
                MainWindow._clear_layout(item.layout())

    def choose_output(self):
        start = self.out_edit.text() or (engine.default_output_path(self.input_path) if self.input_path else "")
        f, _ = QFileDialog.getSaveFileName(self, tr("Opslaan als"), start,
                                           "MP4 (*.mp4);;Matroska (*.mkv);;QuickTime (*.mov)")
        if f:
            if not Path(f).suffix:
                f += ".mp4"
            self.out_edit.setText(f)

    # ---------------------------------------------------------- drag and drop

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = []
        for p in (u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()):
            files += self._media_in_folder(p) if os.path.isdir(p) else [p]
        if len(files) == 1:
            self.open_file(files[0])
        elif files:
            self.batch_add(files)
            self.tabs.setCurrentIndex(TAB_BATCH)

    # ---------------------------------------------------------- tasks

    def _busy(self):
        return any(w is not None and w.isRunning() for w in (self.export_worker, self.tune_worker, self.batch_worker)) \
            or any(isinstance(w, AnalyzeWorker) and w.isRunning() for w in self.workers)

    def _update_buttons(self):
        busy = self._busy()
        has = self.input_path is not None
        self.btn_analyze.setEnabled(has and not busy)
        self.btn_ai.setEnabled(has and self.analysis is not None and not busy and quality.available()
                               and not self.light_mode)
        if self.light_mode:
            self.btn_ai.setToolTip(tr("Niet beschikbaar in de lichte modus (menu Beeld)."))
        self.btn_export.setEnabled(has and not busy)
        self.btn_export2.setEnabled(has and not busy)
        self.btn_open.setEnabled(not busy)
        self.btn_play.setEnabled(self.player.available and has)
        if not self.player.available:
            self.btn_play.setToolTip(tr("Afspelen niet beschikbaar (QtMultimedia ontbreekt)"))

    def _track(self, worker):
        self.workers.add(worker)
        worker.finished.connect(lambda w=worker: (self.workers.discard(w), self._update_buttons()))
        worker.start()
        self._update_buttons()

    def _progress(self, frac=None, text=None, cancellable=False):
        if text is not None:
            self.lbl_stage.setText(text)
        if frac is None:
            self.pbar.setVisible(False)
            self.btn_cancel.setVisible(False)
        else:
            self.pbar.setVisible(True)
            self.pbar.setValue(int(frac * 1000))
            if cancellable:
                self.btn_cancel.setVisible(True)

    def start_analysis(self):
        if not self.input_path or self._busy():
            return
        self._progress(0, tr("Analyseren: niveaus, spraak, spectrum, ruis…"))
        w = AnalyzeWorker(self.input_path)
        w.progress.connect(lambda f: self._progress(f))
        w.done.connect(self._on_analysis)
        w.failed.connect(self._on_analysis_failed)
        self._track(w)

    def _on_analysis_failed(self, e):
        self._progress(None, tr("Analyse mislukt"))
        self.log(tr("Analyse mislukt: {e}").format(e=e))
        self.wave.placeholder = tr("Analyse mislukt")
        self.wave.update()
        QMessageBox.warning(self, tr("Analyse mislukt"), e)

    def _on_analysis(self, a, rec, findings):
        if a.info.get("path") != self.input_path:
            return
        self.analysis, self.recommended, self.findings = a, rec, findings
        self._progress(None, tr("Analyse klaar"))
        self._show_analysis(a.preview_start, None)
        self.log(tr("Analyse: ") + " | ".join(f.title for f in findings))
        preset = self.cmb_preset.currentData()
        self.apply_preset(preset if preset not in (None, "custom", "ai") else "auto")
        pending, self.pending_project = self.pending_project, None
        if pending and pending.get("media") == self.input_path:
            if pending.get("settings"):
                self.set_settings(ChainSettings.from_dict(pending["settings"]))
                self._set_preset_label("custom")
            self.cuts, self.cut_undo, self.cut_redo = [], [], []
            self._set_cuts([tuple(c) for c in pending.get("cuts", [])], record=False)
            if pending.get("preview_start") is not None:
                self.wave.set_preview(float(pending["preview_start"]), self.wave.preview_len)
            self.project_dirty = False
            self._update_title()
        self._update_buttons()
        self.render_preview()
        if self.chk_auto_ai.isChecked() and quality.available():
            QTimer.singleShot(100, self.start_tune)

    def _show_analysis(self, preview_start, preview_len):
        a = self.analysis
        dur = min(a.info.get("duration") or a.analysed_seconds, a.analysed_seconds)
        self.wave.set_data(a.env_peak, dur, a.speech_segments)
        self.timeline.set_media(self._duration() or dur, a.env_peak, a.speech_segments)
        self.timeline.set_cuts(self.cuts)
        self._apply_cuts()
        plen = preview_len or min(float(self.cmb_len.currentData()), max(dur, 1.0))
        self.wave.set_preview(preview_start, plen)
        self.spectrum.set_analysis(a)
        self.chip_speech.setText(tr("spraak {p} · {n} fragmenten").format(p=f"{a.speech_ratio:.0%}",
                                                                        n=len(a.speech_segments)))
        self.chip_speech.setVisible(True)
        self.tile_lufs.set_values(a.integrated_lufs, None, -16)
        self.tile_snr.set_values(a.snr_db)
        self.tile_pres.set_values(a.presence_deficit_db)
        self.tile_spread.set_values(a.speech_spread_db)
        self._clear_layout(self.findings_box)
        order = {"bad": 0, "warn": 1, "info": 2, "ok": 3}
        for f in sorted(self.findings, key=lambda f: order.get(f.level, 9)):
            self.findings_box.addWidget(FindingItem(f.level, f.title, f.detail))

    def start_tune(self):
        if not self.analysis or self._busy() or not quality.available() or self.light_mode:
            return
        self._progress(0, tr("AI-afstemming: varianten beluisteren met DNSMOS…"), cancellable=True)
        self.log(tr("AI-afstemming gestart"))
        w = TuneWorker(self.input_path, self.analysis, self.settings.copy())
        self.tune_worker = w
        w.progress.connect(lambda f: self._progress(f))
        w.log.connect(self.log)
        w.done.connect(self._on_tuned)
        w.failed.connect(lambda e: (self._progress(None, tr("AI-afstemming: {e}").format(e=e)),
                                    self.log(tr("AI-afstemming: {e}").format(e=e))))
        self._track(w)

    def _on_tuned(self, s, report):
        self.tune_report = report
        self._progress(None, tr("AI-afstemming klaar: kwaliteit {a} → {b}").format(
            a=f"{report.start['ovrl']:.2f}", b=f"{report.final['ovrl']:.2f}"))
        self.set_settings(s)
        self._set_preset_label("ai")
        self._show_tune_report()
        self.log(tr("AI-afstemming: {a} → {b}").format(a=f"{report.start['ovrl']:.2f}", b=f"{report.final['ovrl']:.2f}")
                 + " (" + ", ".join(f"{tr(st.name)}: {tr(st.choice)}" for st in report.steps) + ")")

    def _show_tune_report(self):
        report = self.tune_report
        self._clear_layout(self.tune_box)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        rows = [(tr("Origineel"), report.original), (tr("Aanbevolen"), report.start)]
        rows += [(f"{tr(st.name)}: {tr(st.choice)}", st.scores) for st in report.steps]
        for c, h in enumerate((tr("STEM"), tr("ACHTERGROND"), tr("TOTAAL")), 1):
            g.addWidget(label(h, "Overline"), 0, c)
        for r, (name, sc) in enumerate(rows, 1):
            g.addWidget(label(name, "Dim"), r, 0)
            for c, k in enumerate(("sig", "bak", "ovrl"), 1):
                lv = label(f"{sc[k]:.2f}")
                if k == "ovrl" and r == len(rows):
                    lv.setStyleSheet(f"color: {T.OK}; font-weight: 700;")
                g.addWidget(lv, r, c)
        w = QWidget()
        w.setLayout(g)
        self.tune_box.addWidget(w)
        self.tune_box.addWidget(label(tr("{n} varianten beoordeeld. Schaal 1–5 (DNSMOS P.835). Verschillen onder "
                                         "0,03 zijn niet betekenisvol.").format(n=report.evaluations), "Faint",
                                      wrap=True))

    def start_export(self):
        if not self.input_path or self._busy():
            return
        out = self.out_edit.text().strip() or engine.default_output_path(self.input_path)
        if not Path(out).suffix:
            out += ".mp4"
        self.out_edit.setText(out)
        if Path(out).resolve() == Path(self.input_path).resolve():
            QMessageBox.warning(self, tr("Fout"), tr("Het uitvoerbestand mag niet het origineel zijn."))
            return
        if Path(out).exists():
            r = QMessageBox.question(self, tr("Bestaat al"), tr("{name} bestaat al. Overschrijven?").format(
                name=Path(out).name))
            if r != QMessageBox.StandardButton.Yes:
                return
        self.player.stop()
        self._progress(0, tr("Exporteren…"), cancellable=True)
        self.tabs.setCurrentIndex(TAB_EXPORT)
        self.lbl_export.setText("")
        self.btn_open_folder.setVisible(False)
        self.log(tr("Export → {out}").format(out=out))
        w = ExportWorker(self.input_path, out, self.settings.copy(), TranscribeSettings(**self.ts.__dict__),
                         cuts=list(self.cuts))
        if self.cuts:
            self.log(tr("Export met {n} knip(pen): het beeld wordt opnieuw gecodeerd.").format(n=len(self.cuts)))
        self.export_worker = w
        w.progress.connect(lambda f: self._progress(f))
        w.stage.connect(lambda s: self._progress(text=tr("Exporteren: {stage}…").format(stage=tr(s))))
        w.log.connect(self.log)
        w.done.connect(self._on_exported)
        w.failed.connect(self._on_export_failed)
        self._track(w)

    def _on_exported(self, out, transcripts):
        self._progress(None, tr("Export klaar"))
        self.last_output = out
        extra = "".join(f"\n• {Path(t).name}" for t in transcripts)
        self.lbl_export.setText(tr("✓ Opgeslagen: {out}").format(out=out) + extra)
        self.btn_open_folder.setVisible(True)
        self.log(tr("Klaar: {out}").format(out=out))
        QApplication.alert(self)

    def _on_export_failed(self, e):
        cancelled = e == tr("Geannuleerd.")
        self._progress(None, tr("Export geannuleerd") if cancelled else tr("Export mislukt"))
        self.log(tr("Export: {e}").format(e=e))
        if not cancelled:
            QMessageBox.critical(self, tr("Export mislukt"), e)

    def _open_output_folder(self):
        out = self.last_output or self.out_edit.text()
        if out:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).parent)))

    def cancel_task(self):
        for w in (self.export_worker, self.tune_worker, self.batch_worker):
            if w is not None and w.isRunning():
                w.cancel()
        self._progress(None, tr("Annuleren…"))

    # ---------------------------------------------------------- preview

    def _on_len_changed(self):
        self._sync_menu()
        if self.analysis:
            dur = min(self.analysis.info.get("duration") or 0, self.analysis.analysed_seconds) or 1
            plen = min(float(self.cmb_len.currentData()), dur)
            self.wave.set_preview(min(self.wave.preview_start, max(dur - plen, 0)), plen)
            self.schedule_preview(0)

    def schedule_preview(self, delay=None):
        if not self.input_path or not self.analysis:
            return
        self.preview_stale = True
        if delay is None:
            if not self.chk_live.isChecked():
                self.lbl_preview.setText(tr("preview verouderd · druk op ▶ of F5"))
                return
            delay = 650
        self.preview_timer.start(delay)

    def render_preview(self):
        if not self.input_path or not self.analysis:
            return
        if self.preview_worker is not None and self.preview_worker.isRunning():
            self.preview_pending = True
            self.preview_worker.cancel()
            return
        self.preview_counter += 1
        outdir = os.path.join(self.tmp, f"p{self.preview_counter}")
        self.preview_dirs.append(outdir)
        while len(self.preview_dirs) > 3:
            cleanup_dir(self.preview_dirs.pop(0))
        self.lbl_preview.setText(tr("preview renderen…"))
        self.preview_stale = False
        w = PreviewWorker(self.input_path, self.wave.preview_start, self.wave.preview_len,
                          self.settings.copy(), self.chk_match.isChecked(), outdir,
                          monitor=self.chk_monitor.isChecked(), dnsmos=not self.light_mode)
        self.preview_worker = w
        w.rendered.connect(self._on_preview_rendered)
        w.metrics.connect(self._on_preview_metrics)
        w.failed.connect(lambda e: (self.lbl_preview.setText(tr("preview mislukt")),
                                    self.log(tr("Preview: {e}").format(e=e))))
        w.finished.connect(self._on_preview_finished)
        w.start()

    def _on_preview_finished(self):
        if self.preview_pending:
            self.preview_pending = False
            self.render_preview()

    def _on_preview_rendered(self, src, proc):
        if self.preview_pending:
            return
        was_playing = self.player.is_playing() or self.play_after_render
        pos = self.player.position_ms() if not self.play_after_render else 0
        self.play_after_render = False
        self.player.load(src, proc)
        self.lbl_preview.setText(tr("preview klaar · metingen…"))
        if was_playing:
            self.player.seek(pos / 1000)
            self.player.toggle()

    def _on_preview_metrics(self, before, after):
        if self.preview_pending:
            return
        self.last_metrics = (before, after)
        self.lbl_preview.setText(tr("preview {a}–{b}").format(
            a=fmt_time(self.wave.preview_start), b=fmt_time(self.wave.preview_start + self.wave.preview_len)))
        a = self.analysis
        target = self.settings.target_lufs if self.settings.loudness_enabled else -16
        self.tile_lufs.set_values(a.integrated_lufs if a else before["lufs"], after["lufs"], target)
        self.tile_snr.set_values(before["snr"], after["snr"])
        self.tile_pres.set_values(before["presence"], after["presence"])
        self.tile_spread.set_values(before["spread"], after["spread"])
        qb, qa = before.get("dnsmos"), after.get("dnsmos")
        self.tile_q.set_values(qb["ovrl"] if qb else None, qa["ovrl"] if qa else None)
        self.spectrum.set_measured(after.get("analysis"))

    def _on_monitor_toggled(self, on):
        self.btn_b.setText("B  " + (tr("Verwijderd") if on else tr("Verbeterd")))
        if on:
            self.set_ab(1)
        self.schedule_preview(0)
        self._sync_menu()

    def toggle_play(self):
        if self.stage_stack.currentIndex() == 1:
            self.video_toggle()
            return
        if not self.player.available or not self.input_path or not self.analysis:
            return
        if self.preview_stale or not self.player.loaded:
            self.play_after_render = True
            self.render_preview()
            return
        self.player.toggle()

    def set_ab(self, i):
        self.player.set_active(i)
        (self.btn_a if i == 0 else self.btn_b).setChecked(True)
        self._sync_menu()

    def _on_play_position(self, t):
        self.wave.set_playhead(self.wave.preview_start + t)
        self.lbl_time.setText(f"{fmt_time(t)} / {fmt_time(self.wave.preview_len)}")

    def _on_playing(self, on):
        self.btn_play.setText("❚❚" if on else "▶")
        if not on and self.player.position_ms() == 0:
            self.wave.set_playhead(None)

    # ---------------------------------------------------------- batch

    def _media_in_folder(self, folder):
        exts = {f".{e}" for e in VIDEO_EXTS}
        return sorted(str(p) for p in Path(folder).iterdir()
                      if p.is_file() and p.suffix.lower() in exts and "_verbeterd" not in p.stem)

    def batch_add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("Bestanden toevoegen"), self.qs.value("last_dir", ""),
                                                file_filter())
        self.batch_add(files)

    def batch_add_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("Map toevoegen"), self.qs.value("last_dir", ""))
        if d:
            self.batch_add(self._media_in_folder(d))

    def batch_add(self, files, quiet=False):
        existing = {self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in range(self.table.rowCount())}
        for f in files:
            f = str(Path(f).resolve())
            if f in existing:
                continue
            existing.add(f)
            r = self.table.rowCount()
            self.table.insertRow(r)
            it = QTableWidgetItem(Path(f).name)
            it.setData(Qt.ItemDataRole.UserRole, f)
            it.setToolTip(f)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(tr("Wachtrij")))
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setFixedHeight(8)
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(8, 0, 8, 0)
            hl.addWidget(bar)
            self.table.setCellWidget(r, 2, holder)
        if not quiet:
            self.log(tr("Batch: {n} bestanden in de wachtrij").format(n=self.table.rowCount()))

    def batch_clear(self):
        if self.batch_worker and self.batch_worker.isRunning():
            return
        self.table.setRowCount(0)
        self.batch_bar.setValue(0)

    def _batch_dest_changed(self):
        if self.cmb_dest.currentData() == "pick":
            d = QFileDialog.getExistingDirectory(self, tr("Uitvoermap kiezen"), self.qs.value("last_dir", ""))
            if d:
                self.batch_dir = d
                self.cmb_dest.setItemText(2, tr("Map: {d}").format(d=d))
            else:
                self.cmb_dest.setCurrentIndex(0)

    def _batch_output(self, src):
        p = Path(src)
        name = f"{p.stem}_verbeterd{Path(engine.default_output_path(src)).suffix}"
        dest = self.cmb_dest.currentData()
        if dest == "sub":
            return str(p.parent / "verbeterd" / name)
        if dest == "pick" and self.batch_dir:
            return str(Path(self.batch_dir) / name)
        return str(p.with_name(name))

    def toggle_batch(self):
        if self.batch_worker and self.batch_worker.isRunning():
            self.batch_worker.cancel()
            self.btn_batch.setText(tr("Stoppen…"))
            return
        if self._busy():
            return
        jobs = []
        for r in range(self.table.rowCount()):
            src = self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)
            jobs.append((r, src, self._batch_output(src)))
            self.table.item(r, 1).setText(tr("Wachtrij"))
            self.table.item(r, 1).setForeground(T.qc(T.TEXT_DIM))
            self._row_bar(r).setValue(0)
        if not jobs:
            QMessageBox.information(self, tr("Batch"), tr("Voeg eerst bestanden of een map toe."))
            return
        self.player.stop()
        w = BatchWorker(jobs, self.settings.copy(), TranscribeSettings(**self.ts.__dict__),
                        auto=self.rb_auto.isChecked(), fine=self.chk_batch_ai.isChecked(),
                        skip_existing=self.chk_skip.isChecked())
        self.batch_worker = w
        w.row_status.connect(self._batch_row_status)
        w.row_progress.connect(lambda r, f: self._row_bar(r).setValue(int(f * 1000)))
        w.overall.connect(lambda f: (self.batch_bar.setValue(int(f * 1000)), self._progress(f)))
        w.log.connect(self.log)
        w.finished_all.connect(self._batch_done)
        self.btn_batch.setText(tr("Batch stoppen"))
        self._progress(0, tr("Batch: {n} bestanden").format(n=len(jobs)), cancellable=True)
        self._track(w)

    def _row_bar(self, r):
        return self.table.cellWidget(r, 2).findChild(QProgressBar)

    def _batch_row_status(self, r, text, level):
        it = self.table.item(r, 1)
        it.setText(text)
        it.setForeground(T.qc(T.LEVEL_COLORS[level] if level in ("ok", "warn", "bad") else T.TEXT_DIM))
        self.table.scrollToItem(it)

    def _batch_done(self, ok, fail):
        self.btn_batch.setText(tr("Batch starten"))
        msg = tr("Batch klaar: {ok} gelukt, {fail} mislukt").format(ok=ok, fail=fail)
        self._progress(None, msg)
        self.log(msg)
        QApplication.alert(self)

    # ---------------------------------------------------------- video editor

    def set_stage_page(self, i):
        self.stage_stack.setCurrentIndex(i)
        (self.btn_view_sound, self.btn_view_video, self.btn_view_rec)[i].setChecked(True)
        if i in (1, 2):
            self.player.stop()
        if i == 1:
            self._ensure_thumbs()
        else:
            self.video.pause()
        if i == 2:
            self._start_input()
        elif self.recorder.writer is None:
            self.recorder.stop()
        self._update_edit_buttons()
        self._sync_menu()

    def _duration(self):
        return (self.file_info or {}).get("duration") or 0.0

    def _ensure_thumbs(self):
        if not self.input_path or not (self.file_info or {}).get("has_video"):
            return
        if self.thumb_pixmap is not None or (self.thumb_worker and self.thumb_worker.isRunning()):
            return
        out = os.path.join(self.tmp, f"thumbs_{abs(hash(self.input_path))}.png")
        self.thumb_worker = ThumbWorker(self.input_path, self._duration(), out)
        self.thumb_worker.done.connect(self._on_thumbs)
        self.thumb_worker.start()

    def _on_thumbs(self, path, for_input):
        if for_input != self.input_path or not path:
            return
        from PyQt6.QtGui import QPixmap
        self.thumb_pixmap = QPixmap(path)
        self.timeline.set_thumbs(self.thumb_pixmap)

    def video_toggle(self):
        if not self.input_path:
            return
        pos = self.video.position_s()
        cut = self._cut_at(pos)
        if cut and not self.video.is_playing():
            self.video.seek(cut[1])
        self.video.toggle()

    def video_seek(self, t):
        self.video.seek(min(max(t, 0.0), self._duration()))

    def video_step(self, frames):
        fps = (self.file_info or {}).get("fps") or 30.0
        self.video.pause()
        self.video_seek(self.video.position_s() + frames / fps)

    def _cut_at(self, t):
        return next(((a, b) for a, b in self.cuts if a <= t < b - 0.02), None)

    def _on_video_position(self, t):
        cut = self._cut_at(t)
        if cut and self.video.is_playing():
            if cut[1] >= self._duration() - 0.05:
                self.video.pause()
            else:
                self.video.seek(cut[1])
            return
        self.timeline.set_playhead(t)
        self.lbl_vtime.setText(f"{fmt_time_ms(t)} / {fmt_time_ms(self._duration())}")

    def _selection(self):
        return self.timeline.sel if self.timeline.sel and abs(self.timeline.sel[1] - self.timeline.sel[0]) > 0.02 else None

    def edit_set_in(self):
        t = self.timeline.playhead
        end = max(self.timeline.sel) if self.timeline.sel else self._duration()
        self.timeline.set_selection((t, max(end, t + 0.05)))
        self._update_edit_buttons()

    def edit_set_out(self):
        t = self.timeline.playhead
        start = min(self.timeline.sel) if self.timeline.sel else 0.0
        self.timeline.set_selection((min(start, t - 0.05), t))
        self._update_edit_buttons()

    def _set_cuts(self, cuts, record=True):
        new = engine.normalize_cuts(cuts, self._duration())
        if record and new != self.cuts:
            self.cut_undo.append(list(self.cuts))
            self.cut_redo.clear()
        self.cuts = new
        self._apply_cuts()
        if record:
            self._mark_dirty()

    def _apply_cuts(self):
        dur = self._duration()
        self.timeline.set_cuts(self.cuts)
        self.cut_list.clear()
        from PyQt6.QtWidgets import QListWidgetItem
        for a, b in self.cuts:
            it = QListWidgetItem(f"{fmt_time_ms(a)} – {fmt_time_ms(b)}   ({b - a:.2f} s)")
            it.setData(Qt.ItemDataRole.UserRole, (a, b))
            self.cut_list.addItem(it)
        removed = sum(b - a for a, b in self.cuts)
        if self.cuts:
            self.lbl_out_dur.setText(tr("Resultaat {d} (−{r} s)").format(d=fmt_time_ms(dur - removed), r=f"{removed:.1f}"))
            self.lbl_export_cuts.setText(tr("{n} stuk(ken) weggeknipt ({r} s): het beeld wordt opnieuw gecodeerd met "
                                            "de instellingen hieronder.").format(n=len(self.cuts), r=f"{removed:.1f}"))
        else:
            self.lbl_out_dur.setText(tr("Volledige video {d}").format(d=fmt_time_ms(dur)) if dur else "")
            self.lbl_export_cuts.setText(tr("Niets weggeknipt: het beeld wordt ongewijzigd gekopieerd."))
        self._update_edit_buttons()

    def _update_edit_buttons(self):
        if not hasattr(self, "edit_buttons"):
            return
        has = self.input_path is not None and self._duration() > 0
        sel = self._selection() is not None
        states = {"in": has, "out": has, "cut": has and sel, "keep": has and sel, "undo": bool(self.cut_undo),
                  "redo": bool(self.cut_redo), "clear": bool(self.cuts),
                  "pauses": has and self.analysis is not None, "restore": bool(self.cuts)}
        for k, b in self.edit_buttons.items():
            b.setEnabled(states.get(k, has))
        editor = self.stage_stack.currentIndex() == 1
        for a, key in getattr(self, "edit_actions", []):
            a.setEnabled(editor and states.get(key, has))

    def edit_cut_selection(self):
        sel = self._selection()
        if sel:
            self._set_cuts(self.cuts + [sel])
            self.timeline.set_selection(None)
            self.video_seek(sel[0])

    def edit_keep_selection(self):
        sel = self._selection()
        if sel:
            self._set_cuts(self.cuts + [(0.0, sel[0]), (sel[1], self._duration())])
            self.timeline.set_selection(None)
            self.video_seek(sel[0])

    def edit_remove_pauses(self):
        if not self.analysis:
            return
        min_pause, pad = self.spn_pause.value(), self.spn_pad.value()
        dur = min(self._duration(), self.analysis.analysed_seconds) or self._duration()
        edges = [0.0] + [t for seg in self.analysis.speech_segments for t in seg] + [dur]
        new = []
        for i in range(0, len(edges) - 1, 2):
            a = edges[i] + (pad if i > 0 else 0.0)
            b = edges[i + 1] - (pad if i + 1 < len(edges) - 1 else 0.0)
            if b - a >= max(min_pause - 2 * pad, 0.05) and edges[i + 1] - edges[i] >= min_pause:
                new.append((a, b))
        if not new:
            self.lbl_stage.setText(tr("Geen pauzes langer dan {s} s gevonden").format(s=f"{min_pause:g}"))
            return
        self._set_cuts(self.cuts + new)
        self.lbl_stage.setText(tr("{n} pauzes weggeknipt, samen {d} s").format(
            n=len(new), d=f"{sum(b - a for a, b in new):.1f}"))

    def edit_restore_selected(self):
        it = self.cut_list.currentItem()
        if it:
            a, b = it.data(Qt.ItemDataRole.UserRole)
            self._set_cuts([c for c in self.cuts if c != (a, b)])

    def edit_undo(self):
        if self.cut_undo:
            self.cut_redo.append(list(self.cuts))
            self.cuts = self.cut_undo.pop()
            self._apply_cuts()

    def edit_redo(self):
        if self.cut_redo:
            self.cut_undo.append(list(self.cuts))
            self.cuts = self.cut_redo.pop()
            self._apply_cuts()

    def edit_clear(self):
        self._set_cuts([])

    # ---------------------------------------------------------- recording

    def _fill_inputs(self):
        current = self.cmb_input.currentData()
        self.cmb_input.blockSignals(True)
        self.cmb_input.clear()
        default_index = 0
        for i, (dev_id, name, is_default) in enumerate(self.recorder.devices()):
            self.cmb_input.addItem(name + ("  ·  " + tr("standaard") if is_default else ""), dev_id)
            if is_default:
                default_index = i
        if not self.cmb_input.count():
            self.cmb_input.addItem(tr("Geen microfoon gevonden"), None)
        i = self.cmb_input.findData(current)
        self.cmb_input.setCurrentIndex(i if i >= 0 else default_index)
        self.cmb_input.blockSignals(False)

    def _start_input(self):
        if self.recorder.writer is not None or self.stage_stack.currentIndex() != 2:
            return
        if not self.cmb_input.count():
            self._fill_inputs()
        self.meter.reset()
        dev = self.cmb_input.currentData()
        ok = dev is not None and self.recorder.start(dev, self.cmb_rec_channels.currentData(),
                                                      self.sl_rec_gain.value() / 100)
        self.btn_record.setEnabled(bool(ok))
        if ok and self.chk_rec_monitor.isChecked():
            self.recorder.set_monitor(True)
        self.lbl_rec_dir.setText(tr("Opnames worden bewaard in: {d}").format(d=short_path(self._recordings_dir())))

    def _on_levels(self, peak, rms, clipped):
        self.meter.push(peak, rms, clipped)
        self.lbl_levels.setText(tr("Piek {p} dBFS  ·  gemiddeld {r} dBFS  ·  clips {c}").format(
            p=f"{self.meter.hold:.1f}", r=f"{self.meter.rms:.1f}", c=self.meter.clips))

    def _on_record_error(self, code):
        self.btn_record.setEnabled(False)
        self.lbl_levels.setText({"no-device": tr("Geen microfoon gevonden."),
                                 "QtMultimedia": tr("Opnemen niet beschikbaar (QtMultimedia ontbreekt).")}.get(
            code, tr("De microfoon kon niet worden gestart.")))

    def _recordings_dir(self):
        if self.project:
            d = Path(self.project["path"]).parent / "opnames"
        else:
            d = Path(self.qs.value("record_dir", str(Path.home() / "ViAuTu" / "opnames")))
        return d

    def toggle_recording(self):
        if self.recorder.writer is not None:
            self.stop_recording()
            return
        import datetime
        d = self._recordings_dir()
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"opname_{datetime.datetime.now():%Y%m%d_%H%M%S}.wav"
        if self.recorder.source is None:
            self._start_input()
        if self.recorder.record(path):
            self.btn_record.setText("■  " + tr("Stoppen"))
            self.cmb_input.setEnabled(False)
            self.cmb_rec_channels.setEnabled(False)
            self.rec_timer.start()
            self.log(tr("Opname gestart: {p}").format(p=path))

    def _update_rec_time(self):
        t = self.recorder.elapsed()
        self.lbl_rec_time.setText(f"{int(t // 60)}:{t % 60:04.1f}")

    def stop_recording(self):
        result = self.recorder.stop_recording()
        self.rec_timer.stop()
        self.btn_record.setText("●  " + tr("Opnemen"))
        self.cmb_input.setEnabled(True)
        self.cmb_rec_channels.setEnabled(True)
        if not result:
            return
        path, seconds = result
        from PyQt6.QtWidgets import QListWidgetItem
        it = QListWidgetItem(f"{Path(path).name}   ({seconds:.1f} s)")
        it.setData(Qt.ItemDataRole.UserRole, path)
        self.rec_list.insertItem(0, it)
        self.log(tr("Opname opgeslagen: {p} ({s} s)").format(p=path, s=f"{seconds:.1f}"))
        if self.project:
            self.project.setdefault("recordings", []).append(path)
            self._mark_dirty()
        if self.chk_rec_open.isChecked() and seconds >= 1.0:
            self.recorder.stop()
            self.set_stage_page(0)
            self.open_file(path)

    # ---------------------------------------------------------- projects

    def new_project(self):
        name, ok = QInputDialog.getText(self, tr("Nieuw project"), tr("Naam van het project:"))
        name = name.strip()
        if not ok or not name:
            return
        safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in name).strip() or "project"
        base = QFileDialog.getExistingDirectory(self, tr("Waar komt de projectmap?"),
                                                self.qs.value("project_dir", str(Path.home() / "ViAuTu")))
        if not base:
            return
        folder = Path(base) / safe
        path = folder / f"{safe}{PROJECT_EXT}"
        if path.exists():
            QMessageBox.warning(self, tr("Nieuw project"), tr("Er bestaat al een project met die naam in deze map."))
            return
        folder.mkdir(parents=True, exist_ok=True)
        self.qs.setValue("project_dir", base)
        self.project = {"path": str(path), "name": name, "recordings": []}
        self._write_project()
        self.recent = [str(path)] + [f for f in self.recent if f != str(path)][:9]
        self._fill_recent()
        self.lbl_stage.setText(tr("Project '{n}' aangemaakt in {d}").format(n=name, d=folder))
        if self.stage_stack.currentIndex() == 2:
            self.lbl_rec_dir.setText(tr("Opnames worden bewaard in: {d}").format(d=short_path(self._recordings_dir())))

    def _project_data(self):
        folder = Path(self.project["path"]).parent

        def rel(p):
            try:
                return str(Path(p).resolve().relative_to(folder))
            except ValueError:
                return str(p)
        return {
            "format": "viautu-project", "version": 1, "app_version": __version__,
            "name": self.project["name"],
            "media": rel(self.input_path) if self.input_path else None,
            "settings": self.settings.to_dict() if self.input_path else None,
            "cuts": [list(c) for c in self.cuts],
            "preview_start": self.wave.preview_start if self.analysis else None,
            "output": self.out_edit.text() or None,
            "recordings": [rel(p) for p in self.project.get("recordings", [])],
        }

    def _write_project(self):
        data = self._project_data()
        tmp = self.project["path"] + ".tmp"
        Path(tmp).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.project["path"])
        self.project_dirty = False
        self._update_title()

    def save_project(self, save_as=False):
        if self.project is None or save_as:
            start = self.qs.value("project_dir", str(Path.home() / "ViAuTu"))
            if self.input_path:
                start = str(Path(start) / (Path(self.input_path).stem + PROJECT_EXT))
            f, _ = QFileDialog.getSaveFileName(self, tr("Project opslaan als"), start,
                                               tr("ViAuTu-project (*{ext})").format(ext=PROJECT_EXT))
            if not f:
                return
            if not f.endswith(PROJECT_EXT):
                f += PROJECT_EXT
            recordings = (self.project or {}).get("recordings", [])
            self.project = {"path": f, "name": Path(f).stem, "recordings": recordings}
            self.recent = [f] + [x for x in self.recent if x != f][:9]
            self._fill_recent()
        self._write_project()
        self.lbl_stage.setText(tr("Project opgeslagen: {p}").format(p=self.project["path"]))

    def open_project_dialog(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Project openen"), self.qs.value("project_dir", ""),
                                           tr("ViAuTu-project (*{ext})").format(ext=PROJECT_EXT))
        if f:
            self.open_project(f)

    def open_project(self, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("format") != "viautu-project":
                raise ValueError(tr("geen ViAuTu-project"))
        except Exception as e:
            QMessageBox.warning(self, tr("Project openen"), tr("Kan project niet lezen: {e}").format(e=e))
            return
        folder = Path(path).parent

        def absolute(p):
            return str((folder / p).resolve()) if p and not Path(p).is_absolute() else p
        self.project = {"path": str(Path(path).resolve()), "name": data.get("name") or Path(path).stem,
                        "recordings": [absolute(p) for p in data.get("recordings", [])]}
        self.recent = [self.project["path"]] + [f for f in self.recent if f != self.project["path"]][:9]
        self._fill_recent()
        self.rec_list.clear()
        from PyQt6.QtWidgets import QListWidgetItem
        for r in self.project["recordings"]:
            if os.path.isfile(r):
                it = QListWidgetItem(Path(r).name)
                it.setData(Qt.ItemDataRole.UserRole, r)
                self.rec_list.addItem(it)
        media = absolute(data.get("media"))
        self.project_dirty = False
        self._update_title()
        if media and os.path.isfile(media):
            self.pending_project = dict(data, media=str(Path(media).resolve()))
            self.open_file(media)
            if data.get("output"):
                self.out_edit.setText(data["output"])
        elif media:
            QMessageBox.warning(self, tr("Project openen"),
                                tr("Het bestand van dit project is niet gevonden:\n{p}").format(p=media))
        self.lbl_stage.setText(tr("Project geopend: {n}").format(n=self.project["name"]))

    # ---------------------------------------------------------- help

    def show_shortcuts(self):
        rows = [("Ctrl+O", tr("Video openen")), ("Ctrl+R", tr("Opnieuw analyseren")),
                ("Ctrl+Shift+R", tr("AI-afstemming starten")), ("Ctrl+E", tr("Exporteren")),
                (tr("Spatie"), tr("Afspelen / pauzeren")), ("A / B", tr("Origineel / verbeterd beluisteren")),
                ("F5", tr("Preview opnieuw renderen")), ("Ctrl+1 … 5", tr("Tabbladen")),
                (tr("Grafiek"), tr("Sleep knooppunten · scroll = Q · dubbelklik = 0 dB · rechtsklik = aan/uit")),
                (tr("Golfvorm"), tr("Klik of sleep om het previewfragment te kiezen"))]
        html = "<table cellspacing='6'>" + "".join(
            f"<tr><td><b>{k}</b></td><td>&nbsp;&nbsp;{v}</td></tr>" for k, v in rows) + "</table>"
        QMessageBox.information(self, tr("Sneltoetsen"), html)

    def open_readme(self):
        name = "README.md" if i18n.language() == "en" else "README.nl.md"
        path = ROOT / name if (ROOT / name).exists() else ROOT / "README.md"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def set_light_mode(self, on):
        self.light_mode = bool(on)
        self.qs.setValue("light_mode", self.light_mode)
        self.tile_q.setVisible(not self.light_mode)
        self._update_buttons()
        self.lbl_stage.setText(tr("Lichte modus aan: geen AI-kwaliteitsmeting en AI-afstemming.") if on
                               else tr("Lichte modus uit"))

    def show_system_check(self, force=False):
        """First start (once per version) or Help -> System check: shows what may not run well here."""
        key = f"syscheck_seen_{__version__}"
        if not force and self.qs.value(key, False, type=bool):
            return
        from . import syscheck
        report = syscheck.run(bench=True)
        self.qs.setValue(key, True)
        if not force and report.level == "ok":
            return
        icons = {"ok": "✓", "warn": "!", "bad": "✕"}
        colours = {"ok": T.OK, "warn": T.WARN, "bad": T.BAD}
        rows = "".join(f"<tr><td style='color:{colours[c.level]}; font-weight:700'>{icons[c.level]}</td>"
                       f"<td>&nbsp;<b>{c.title}</b><br>&nbsp;{c.detail}</td></tr>" for c in report.checks)
        verdict = {"ok": tr("Deze computer is geschikt."), "warn": tr("Werkt, met beperkingen (zie hierboven)."),
                   "bad": tr("Niet aanbevolen: de app kan traag zijn of vastlopen.")}[report.level]
        box = QMessageBox(self)
        box.setWindowTitle(tr("Systeemcontrole"))
        box.setText(f"<b>{report.device}</b><table cellspacing='4'>{rows}</table><p>{verdict}</p>")
        light = None
        if report.light_mode and not self.light_mode:
            light = box.addButton(tr("Lichte modus aanzetten"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Doorgaan") if not force else tr("Sluiten"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if light is not None and box.clickedButton() is light:
            self.set_light_mode(True)

    def show_about(self):
        from .about import AboutDialog
        AboutDialog(self, self.show_release_notes, lambda: self.show_system_check(force=True)).exec()

    def show_release_notes(self):
        from .release_notes import ReleaseNotesDialog
        ReleaseNotesDialog(self).exec()

    # ---------------------------------------------------------- installed languages

    def install_language(self):
        from .language_installer import LanguageDownloadWorker, LanguageSearchDialog
        if self._busy():
            QMessageBox.information(self, tr("Taal installeren"), tr("Wacht tot de huidige taak klaar is."))
            return
        dlg = LanguageSearchDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected:
            return
        code, name, english, api_code = dlg.selected
        progress = QProgressDialog(tr("Vertaling voor {n} wordt gemaakt…").format(n=name), tr("Annuleren"), 0, 1, self)
        progress.setWindowTitle(tr("Taal installeren"))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        self.lang_worker = worker = LanguageDownloadWorker(code, name, english, api_code)
        progress.canceled.connect(worker.requestInterruption)
        worker.progress.connect(lambda done, total: (progress.setMaximum(total), progress.setValue(done)))
        worker.finished_install.connect(lambda complete, err: self._language_installed(progress, code, name,
                                                                                         complete, err))
        worker.start()

    def _language_installed(self, progress, code, name, complete, error):
        progress.close()
        i18n.refresh()
        if code not in i18n.LANGUAGES:
            QMessageBox.warning(self, tr("Taal installeren"),
                                tr("{n} kon niet worden geïnstalleerd: {e}").format(n=name, e=error))
            self._build_menu()
            return
        if not complete:
            QMessageBox.information(self, tr("Taal installeren"), tr(
                "{n} is deels vertaald ({e}). Teksten die nog ontbreken staan in het Engels. Kies de taal later "
                "nog eens bij Taal installeren om verder te gaan.").format(n=name, e=error))
        self.log(tr("Taal geïnstalleerd: {n}").format(n=name))
        if i18n.language() == code:
            i18n.set_language(code)       # reload the updated texts
            self._rebuild_ui()
        else:
            self.change_language(code)

    def remove_language(self):
        from .language_installer import remove_language
        installed = {c: d.get("name", c) for c, d in i18n.installed_languages().items()}
        if not installed:
            QMessageBox.information(self, tr("Taal verwijderen"), tr(
                "Er zijn geen geïnstalleerde talen. Nederlands en Engels zijn ingebouwd."))
            return
        names = list(installed.values())
        name, ok = QInputDialog.getItem(self, tr("Taal verwijderen"), tr("Welke taal?"), names, 0, False)
        if not ok:
            return
        code = next(c for c, n in installed.items() if n == name)
        if QMessageBox.question(self, tr("Taal verwijderen"), tr(
                "{n} verwijderen? Je kunt de taal later opnieuw installeren.").format(n=name)) \
                != QMessageBox.StandardButton.Yes:
            return
        remove_language(code)
        if i18n.language() == code:
            self.change_language("en")
        else:
            self._build_menu()
        self.lbl_stage.setText(tr("{n} is verwijderd.").format(n=name))

    # ---------------------------------------------------------- misc

    def log(self, text):
        self.log_box.appendPlainText(text)

    def closeEvent(self, e):
        if self.recorder.writer is not None:
            self.stop_recording()
        if self.project and self.project_dirty:
            r = QMessageBox.question(self, tr("Project niet opgeslagen"),
                                     tr("Wijzigingen in '{n}' opslaan?").format(n=self.project["name"]),
                                     QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                     | QMessageBox.StandardButton.Cancel)
            if r == QMessageBox.StandardButton.Cancel:
                e.ignore()
                return
            if r == QMessageBox.StandardButton.Save:
                self.save_project()
        self.recorder.stop()
        running = [w for w in (self.export_worker, self.batch_worker, self.tune_worker) if w and w.isRunning()]
        if running:
            r = QMessageBox.question(self, tr("Bezig"), tr("Er loopt nog een taak. Annuleren en afsluiten?"))
            if r != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            for w in running:
                w.cancel()
                w.wait(15000)
        self.player.stop()
        self.video.pause()
        for w in list(self.workers) + [self.preview_worker, self.thumb_worker]:
            if w is not None and w.isRunning():
                if hasattr(w, "cancel"):
                    w.cancel()
                w.wait(5000)
        self._save_state()
        shutil.rmtree(self.tmp, ignore_errors=True)
        e.accept()


def short_path(path):
    """Path for display, with the home folder as ~ (shorter, and no user name in screenshots)."""
    path, home = Path(path), Path.home()
    try:
        return str(Path("~") / path.relative_to(home))
    except ValueError:
        return str(path)


def initial_language(qs):
    saved = qs.value("language", "")
    if saved in i18n.refresh():
        return saved
    return "nl" if QLocale.system().language() == QLocale.Language.Dutch else "en"


def redirect_output_if_windowless():
    """Installed (windowed) builds have no console: sys.stderr is None and every traceback would crash.
    Send output to a log file instead, which is also handy for bug reports."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    from PyQt6.QtCore import QStandardPaths
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
                  or tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "viautu.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log
    return str(folder / "viautu.log")


class StudioApp(QApplication):
    """Receives files opened via Finder / 'Open With' on macOS (they arrive as an event, not in argv)."""

    def __init__(self, argv):
        super().__init__(argv)
        self.window = None
        self.pending = []

    def event(self, e):
        if e.type() == e.Type.FileOpen and e.file():
            if self.window is not None:
                self.window.open_file(e.file())
            else:
                self.pending.append(e.file())
            return True
        return super().event(e)


def main():
    if "--check" in sys.argv:
        from . import syscheck
        i18n.set_language(initial_language(QSettings("ViAuTu", "Studio")))
        report = syscheck.run()
        if sys.stdout is not None:
            print(syscheck.text_report(report))
        sys.exit({"ok": 0, "warn": 0, "bad": 2}[report.level])
    if "--selftest" in sys.argv:
        for name in ("stdout", "stderr"):           # windowed builds have no console
            if getattr(sys, name) is None:
                setattr(sys, name, open(os.devnull, "w"))
        from . import selftest
        i = sys.argv.index("--selftest")
        report = sys.argv[i + 1] if len(sys.argv) > i + 1 else None
        sys.exit(selftest.run(report))
    app = StudioApp(sys.argv)
    app.setApplicationName("ViAuTu Studio")
    app.setOrganizationName("ViAuTu")
    app.setStyle("Fusion")
    app.setFont(T.app_font(9.5))
    app.setStyleSheet(T.STYLESHEET + T.checkmark_css())
    redirect_output_if_windowless()
    i18n.set_language(initial_language(QSettings("ViAuTu", "Studio")))
    w = MainWindow()
    w.show()
    app.window = w
    QTimer.singleShot(600, w.show_system_check)
    files = [a for a in sys.argv[1:] if os.path.isfile(a)] + app.pending
    if files:
        QTimer.singleShot(200, lambda f=files[0]: w.open_file(f))
    sys.exit(app.exec())
