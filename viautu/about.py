"""Help → About ViAuTu Studio: what the app does, every feature, credits and licences, and the system."""

import platform
import sys

from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTabWidget, QTextBrowser, QVBoxLayout

from . import __version__, i18n
from . import theme as T
from .i18n import tr
from .widgets import Logo

PROJECT_URL = "https://github.com/Tropdilee/ViAuTu"
KOFI_URL = "https://ko-fi.com/tropdilee"     # support for the maker


def feature_groups():
    """(title, [items]) per area of the app. Short texts, so installed languages translate them well."""
    return [
        (tr("Analyse"), [
            tr("Automatische analyse zodra je een video of geluid opent"),
            tr("Luidheid (LUFS), ruisvloer, signaal-ruisverhouding en bandbreedte"),
            tr("Spraakdetectie met Silero VAD, toonhoogte van de stem"),
            tr("Brom, clipping, knallen en grote verschillen in volume"),
            tr("Klankbalans vergeleken met het spraakspectrum van ANSI S3.5"),
            tr("Bevindingen met uitleg en aanbevolen instellingen in één klik"),
        ]),
        (tr("Audioketen"), [
            tr("Declipper, declicker en bromfilters"),
            tr("Ruisonderdrukking: spectraal, neuraal (RNNoise) of beide, met een geleerde ruisafdruk"),
            tr("Expander, compressor, leveler, de-esser en exciter"),
            tr("Equalizer met vier banden en hoog- en laagdoorlaatfilter"),
            tr("Mastering: toonhelling, compressie in drie banden en warmte"),
            tr("Piekbegrenzer en luidheid in twee stappen volgens EBU R128"),
            tr("Luidheidsdoelen per platform, zoals YouTube, Spotify en podcasts"),
            tr("Vertraging van de ruisfilters wordt gemeten en gecompenseerd"),
        ]),
        (tr("Luisteren en kijken"), [
            tr("A/B-vergelijking zonder hapering, op gelijk volume"),
            tr("Ruismonitor: hoor wat de ruisonderdrukking weghaalt"),
            tr("Golfvorm met spraakdelen en een vrij te kiezen previewfragment"),
            tr("Spectrum en equalizer met zoom, lagen en een meting na de bewerking"),
            tr("Meters voor en na de bewerking"),
        ]),
        (tr("AI"), [
            tr("AI-kwaliteitsmeting met DNSMOS P.835"),
            tr("AI-afstemming: probeert varianten en kiest de best klinkende instellingen"),
            tr("Lichte modus zet de AI uit op tragere computers"),
        ]),
        (tr("Video bewerken"), [
            tr("Speler en tijdlijn met miniaturen en golfvorm"),
            tr("Begin en eind kiezen, stukken eruit knippen of alleen een stuk houden"),
            tr("Lange stiltes automatisch verwijderen"),
            tr("Ongedaan maken en opnieuw doen"),
            tr("Exacte knippen; het beeld wordt alleen opnieuw gecodeerd als er geknipt is (H.264 of H.265)"),
        ]),
        (tr("Opnemen en projecten"), [
            tr("Opnemen via een microfoon, mono of stereo, met ingangsvolume"),
            tr("Live piekmeter met piekvasthouden, clip-waarschuwing en een geschiedenis van 20 seconden"),
            tr("Meeluisteren met koptelefoon"),
            tr("Projecten (.viautu) bewaren media, instellingen, knippen en opnames"),
        ]),
        (tr("Export en batch"), [
            tr("Export van de verbeterde video of het verbeterde geluidsbestand"),
            tr("Transcriptie met Whisper, ook als SRT-ondertitels, met automatische taalherkenning"),
            tr("Batchverwerking van een hele map, met een eigen analyse per bestand"),
            tr("Eigen voorinstellingen en recente bestanden"),
        ]),
        (tr("App"), [
            tr("Nederlands en Engels ingebouwd; andere talen te installeren via het menu Beeld"),
            tr("Systeemcontrole bij de eerste start en vóór de installatie"),
            tr("Installatieprogramma's voor Windows, macOS en Linux, voor Intel/AMD en voor ARM64"),
            tr("Werkt helemaal op je eigen computer: je bestanden gaan nergens heen"),
        ]),
    ]


def credits():
    return [
        ("FFmpeg", tr("audio- en videobewerking"), "LGPL/GPL"),
        ("Qt / PyQt6", tr("interface, afspelen en opnemen"), "GPL-3.0"),
        ("faster-whisper / Whisper", tr("transcriptie"), "MIT"),
        ("Silero VAD", tr("spraakdetectie"), "MIT"),
        ("RNNoise (Xiph)", tr("neurale ruisonderdrukking"), "BSD-3-Clause"),
        (tr("RNNoise-modellen van Gregor Richards"), tr("modellen voor stem en opnames"), "BSD-3-Clause"),
        ("DNSMOS P.835 (Microsoft)", tr("AI-kwaliteitsmeting"), "CC BY 4.0"),
        ("ONNX Runtime", tr("uitvoeren van de AI-modellen"), "MIT"),
        ("NumPy", tr("rekenen aan geluid"), "BSD-3-Clause"),
    ]


def system_rows():
    from . import syscheck
    ver, line = syscheck.ffmpeg_version()
    return [
        (tr("Versie"), __version__),
        (tr("Systeem"), f"{platform.system()} {platform.release()} ({platform.machine()})"),
        (tr("Apparaat"), syscheck.device_name()),
        ("Python", platform.python_version()),
        ("Qt / PyQt6", f"{QT_VERSION_STR} / {PYQT_VERSION_STR}"),
        ("FFmpeg", line or tr("niet gevonden")),
        (tr("Taal"), i18n.LANGUAGES.get(i18n.language(), i18n.language())),
        (tr("Geïnstalleerd als"), tr("installatiepakket") if getattr(sys, "frozen", False) else tr("broncode")),
    ]


def _browser(html):
    b = QTextBrowser()
    b.document().setDefaultStyleSheet(f"a {{ color: {T.ACCENT}; }} h3 {{ color: {T.ACCENT}; }}")
    b.setOpenExternalLinks(True)
    b.setHtml(html)
    return b


class AboutDialog(QDialog):
    def __init__(self, parent, on_release_notes=None, on_system_check=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Over ViAuTu Studio"))
        self.resize(720, 620)
        v = QVBoxLayout(self)
        head = QHBoxLayout()
        head.addWidget(Logo(56))
        title = QLabel(f"<span style='font-size:17pt; font-weight:700'>ViAuTu Studio</span>"
                       f"<br>{tr('Versie {v}').format(v=__version__)} · GPL-3.0-or-later")
        head.addWidget(title, 1)
        v.addLayout(head)

        tabs = QTabWidget()
        about = (
            "<p>" + tr("ViAuTu Studio maakt spraak in video's en opnames verstaanbaar. Open een bestand: de app "
                       "analyseert het geluid, legt uit wat er mis is en stelt een complete audioketen in. "
                       "Luister met A/B naar het verschil, stel bij waar je wilt en exporteer.") + "</p>"
            "<p>" + tr("Daarnaast kun je video's knippen, geluid opnemen met een live niveaumeter, projecten "
                       "bewaren, transcriberen met ondertitels en hele mappen in één keer verwerken.") + "</p>"
            "<p>" + tr("Alles gebeurt op je eigen computer. Alleen bij het installeren van een extra taal "
                       "worden de teksten van de app online vertaald.") + "</p>"
            "<h3>" + tr("Zo werkt het") + "</h3><ol>"
            + "".join(f"<li>{t}</li>" for t in (
                tr("Open een video of geluid (of neem op)."),
                tr("Bekijk de bevindingen en de aanbevolen instellingen."),
                tr("Luister naar A (origineel) en B (verbeterd) en stel bij."),
                tr("Knip de video als dat nodig is."),
                tr("Exporteer, of bewaar alles als project.")))
            + "</ol>"
            f"<p><a href='{PROJECT_URL}'>{PROJECT_URL}</a></p>"
            "<p>" + tr("Vind je ViAuTu Studio handig? De app is gratis; met je steun via Ko-fi help je de "
                       "verdere ontwikkeling.") + f"<br><a href='{KOFI_URL}'>ko-fi.com/tropdilee</a></p>"
            f"<p style='color:{T.TEXT_FAINT}'>" + tr("Gemaakt door Tropdilee, met ideeën van vrienden die de app "
                                          "gebruiken.") + "</p>")
        tabs.addTab(_browser(about), tr("Over"))
        features = "".join(f"<h3>{t}</h3><ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"
                           for t, items in feature_groups())
        tabs.addTab(_browser(features), tr("Functies"))
        rows = "".join(f"<tr><td><b>{n}</b></td><td>&nbsp;&nbsp;{w}</td><td>&nbsp;&nbsp;{lic}</td></tr>"
                       for n, w, lic in credits())
        intro = tr("ViAuTu Studio is gebouwd op deze vrije software:")
        licence = tr("ViAuTu Studio zelf valt onder de GPL-3.0-or-later: je mag het gebruiken, delen en aanpassen, "
                     "zolang aanpassingen ook vrij blijven.")
        tabs.addTab(_browser(f"<p>{intro}</p><table cellspacing='4'>{rows}</table><p>{licence}</p>"),
                    tr("Met dank aan"))
        sysrows = "".join(f"<tr><td><b>{k}</b></td><td>&nbsp;&nbsp;{val}</td></tr>" for k, val in system_rows())
        tabs.addTab(_browser(f"<table cellspacing='4'>{sysrows}</table>"), tr("Systeem"))
        v.addWidget(tabs, 1)

        buttons = QHBoxLayout()
        for text, fn in ((tr("Release notes"), on_release_notes), (tr("Systeemcontrole…"), on_system_check),
                         (tr("Projectpagina"), lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL)))):
            if fn is not None:
                b = QPushButton(text)
                b.setProperty("variant", "ghost")
                b.clicked.connect(fn)
                buttons.addWidget(b)
        kofi = QPushButton("☕  " + tr("Steun via Ko-fi"))
        kofi.setObjectName("KofiButton")
        kofi.setToolTip(tr("Opent {url} in je browser").format(url=KOFI_URL))
        kofi.setCursor(Qt.CursorShape.PointingHandCursor)
        kofi.setStyleSheet("QPushButton#KofiButton { background: #ff5e5b; color: white; border: none; "
                           "border-radius: 9px; padding: 7px 16px; font-weight: 700; }"
                           "QPushButton#KofiButton:hover { background: #ff7774; }")
        kofi.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KOFI_URL)))
        buttons.addWidget(kofi)
        buttons.addStretch()
        close = QPushButton(tr("Sluiten"))
        close.setProperty("variant", "primary")
        close.clicked.connect(self.accept)
        close.setDefault(True)
        buttons.addWidget(close)
        v.addLayout(buttons)
        tabs.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
