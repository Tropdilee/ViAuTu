# ViAuTu Studio

**Spraak in video's verstaanbaar maken.** ViAuTu Studio analyseert het geluid van een video, zoekt uit
*waarom* de stemmen slecht te verstaan zijn, kiest de instellingen die dat oplossen en bouwt het geluid opnieuw
op. Gemaakt voor opnames uit de praktijk: bodycams, dashcams, telefoons, vergaderingen en interviews. Daarnaast
kun je opnemen, video knippen, transcriberen en hele mappen verwerken, allemaal op je eigen computer.

[English version](README.md) · Licentie: GPL-3.0-or-later · Windows, macOS, Linux · Intel/AMD en ARM64 ·
**[Download de nieuwste versie](https://github.com/Tropdilee/ViAuTu/releases/latest)**

![ViAuTu Studio: analyse, spectrum en EQ, bevindingen](docs/screenshot_nl.png)

## Nieuw in 3.2

- **Opnemen** via een microfoon met een live piekmeter: piekvasthouden, een CLIP-lampje, 20 seconden
  geschiedenis en meeluisteren met koptelefoon. De opname opent voor analyse zodra je stopt.
- **Projecten** (`.viautu`) bewaren een video of opname samen met de instellingen, het knippen en de opnames.
- **Elke taal:** Nederlands en Engels zijn ingebouwd, en Beeld → Taal → Taal installeren… voegt er zo'n 100
  toe.
- **ARM64 overal:** eigen installatieprogramma's voor Windows op ARM (Snapdragon, Surface), Macs met een
  Apple-chip, en Linux op Raspberry Pi 4/5, ARM-borden, ARM-laptops en ARM-servers.
- **Systeemcontrole** vóór de installatie en bij de eerste start, met een lichte modus voor tragere computers.
  Welke apparaten het goed draaien: [docs/DEVICES.md](docs/DEVICES.md) (Engels).
- **Release notes en een venster Over** in het menu Help, met alle functies.

<p align="center">
  <img src="docs/screenshot_record_nl.png" width="49%" alt="Opnemen met live piekmeter">
  <img src="docs/screenshot_editor_nl.png" width="49%" alt="Video bewerken: tijdlijn met een knip">
</p>

Wat er per versie veranderd is: [RELEASE_NOTES.md](RELEASE_NOTES.md) (Engels), ook in de app via Help → Release notes.

## Wat het doet

- **Analyse met één klik.** Het meet de luidheid (EBU R128) en vindt spraak met een neurale spraakdetector (Silero VAD).
  Ook de ruisvloer en signaal/ruis-verhouding, de werkelijke bandbreedte, de grondtoon van de stemmen, netbrom,
  clipping, knallen en tikken, en het volumeverschil tussen stemmen worden gemeten. De klankbalans wordt
  vergeleken met het standaard spraakspectrum uit ANSI S3.5 (de norm voor de spraakverstaanbaarheidsindex).
- **Aanbevelingen met uitleg.** Bij elke bevinding staat welke maatregel is genomen, bijvoorbeeld:
  *"Het bereik 1–4 kHz (medeklinkers) ligt 17 dB onder normale spraak → presence +9 dB rond 2,5 kHz."*
- **AI-afstemming (optioneel).** Het rendert varianten van de instellingen op een fragment en laat het
  spraakkwaliteitsmodel [DNSMOS](viautu/models/README.md) van Microsoft ze beoordelen. De winnaar blijft staan.
- **Een professionele audioketen**, elke stap aan/uit en instelbaar:
  versterking → declipper/declicker → laagafsnijding en bromfilters → ruisonderdrukking (spectraal FFT,
  neuraal RNNoise of beide) → expander → 4-bands EQ → piekbegrenzer → compressor → leveler →
  de-esser/exciter → mastering → luidheidsnormalisatie in twee passes.
- **Ruisprofiel.** De ruisonderdrukking leert de achtergrond uit een pauze in je opname, en met de
  ruis-monitor hoor je precies wat er wordt weggehaald.
- **Interactief spectrum en EQ.** Sleep de EQ-knooppunten over het gemeten spraakspectrum, naast het
  referentiespectrum van spraak en het voorspelde en gemeten resultaat. Zoom in en zet lagen aan of uit.
- **A/B-preview.** Wissel zonder onderbreking tussen origineel en bewerkt, op gelijk volume. Meters tonen de
  waarden voor en na voor luidheid, signaal/ruis, medeklinkertekort, volumeverschil en DNSMOS-kwaliteit.
- **Mastering en luidheid per platform.** Klankkleur, meerbands-compressie en warmte; luidheidsdoelen voor
  YouTube, podcasts, tv en streaming.
- **Video bewerken.** Knip stukken weg, houd alleen een selectie over of laat lange stiltes automatisch
  wegknippen, op een tijdlijn met miniaturen en de golfvorm.
- **Beeld ongewijzigd waar het kan.** Zonder knippen wordt de videostream gekopieerd en nooit opnieuw
  gecodeerd; alleen het geluid wordt opnieuw opgebouwd. Met knippen wordt het beeld opnieuw gecodeerd (H.264
  of H.265), zodat de knippen exact zijn.
- **Opnemen en projecten.** Neem op via een microfoon met een live niveaumeter, en bewaar een opname of video
  met instellingen en knippen in een `.viautu`-project.
- **Transcriptie.** Whisper (faster-whisper) maakt een tekstbestand en SRT-ondertitels.
- **Batchverwerking.** Verwerk een hele map, elk bestand met een eigen analyse.
- **Jouw taal.** Nederlands en Engels zijn ingebouwd en live te wisselen; zo'n 100 andere talen zijn te
  installeren (automatisch online vertaald; alleen de teksten van de app worden verstuurd).
- **Privé.** Alles draait op je eigen computer; je bestanden gaan nergens heen.

<p align="center">
  <img src="docs/screenshot_chain_nl.png" width="49%" alt="De audioketen">
  <img src="docs/about_features_nl.png" width="35%" alt="Over ViAuTu Studio: functies">
</p>

## Installatie

### Installatieprogramma's (aanbevolen)

Download het installatieprogramma voor je systeem van de pagina **Releases**. Alles zit erin: Python, de
modellen en (behalve in de .deb) FFmpeg.

| Systeem | Bestand | Zo werkt het |
|---|---|---|
| Windows 10/11 (Intel/AMD) | `ViAuTu-Studio-…-Windows-x64-Setup.exe` | Uitvoeren. SmartScreen: *Meer info → Toch uitvoeren* (het installatieprogramma is niet digitaal ondertekend) |
| Windows 11 op ARM (Snapdragon, Surface) | `ViAuTu-Studio-…-Windows-arm64-Setup.exe` | Als hierboven |
| macOS (Apple-chip / Intel) | `ViAuTu-Studio-…-macOS-arm64.dmg` / `-x86_64.dmg` | Sleep de app naar Programma's. Eerste keer: zie [hieronder](#eerste-keer-starten-op-een-mac) |
| Debian, Ubuntu, Kali, Mint | `viautu-studio_…_amd64.deb` | `sudo apt install ./viautu-studio_…_amd64.deb` (installeert ook FFmpeg) |
| Elke Linux | `ViAuTu-Studio-…-x86_64.AppImage` | Maak het bestand uitvoerbaar met `chmod +x` en start het |
| Linux op 64-bit ARM: Raspberry Pi 4/5, RK3588- en andere ARM-borden, Jetson, ARM-laptops en -servers | `viautu-studio_…_arm64.deb` of `…-aarch64.AppImage` | Als hierboven. Nodig: een 64-bit systeem met glibc 2.39+ (Debian 13 / Ubuntu 24.04 of nieuwer) |

#### Eerste keer starten op een Mac

De app is niet genotariseerd door Apple (daarvoor is een betaald Apple-ontwikkelaarsaccount nodig), dus macOS
blokkeert hem de eerste keer. Sta hem één keer toe:

1. Dubbelklik op *ViAuTu Studio* in Programma's. macOS meldt dat het de app niet kan controleren: klik op
   *Gereed* (of *OK*).
2. Open **Systeeminstellingen → Privacy en beveiliging**, scrol naar de melding over ViAuTu Studio en klik op
   **Toch openen**. Bevestig met je wachtwoord of Touch ID.
3. Vanaf nu opent de app gewoon, tot je een nieuwe versie installeert.

Vanaf macOS 15 (Sequoia) werkt rechtsklik → *Open* hier niet meer voor. In Terminal doet dit hetzelfde als
*Toch openen*:

```bash
xattr -dr com.apple.quarantine "/Applications/ViAuTu Studio.app"
```

**Welke apparaten het goed draaien en welke problemen hebben:** zie [docs/DEVICES.md](docs/DEVICES.md) (Engels). Elk installatieprogramma doet een systeemcontrole en waarschuwt als een apparaat tekortschiet, maar blokkeert de installatie nooit. Zwakkere apparaten kunnen **Beeld → Lichte modus** gebruiken.

Elk installatieprogramma heeft vóór publicatie de ingebouwde zelftest van de app doorstaan. Je kunt dezelfde
test op je eigen computer draaien: `viautu-studio --selftest`. Zelf bouwen: zie
[packaging/README.md](packaging/README.md).

### Vanaf de broncode

Nodig: **Python 3.10+** en **FFmpeg** (inclusief `ffprobe`).

#### Linux (Ubuntu, Debian, Kali, Mint, Fedora, Arch)

```bash
git clone https://github.com/Tropdilee/ViAuTu.git && cd ViAuTu
./setup_linux.sh
source .venv/bin/activate
python main.py
```

Het script installeert FFmpeg, ondersteuning voor Python venv en `libxcb-cursor0` (nodig voor Qt 6.5+) als die ontbreken.

#### Windows

Dubbelklik op `setup_windows.bat`. Het installeert zo nodig FFmpeg via `winget` en maakt de virtuele omgeving aan.
Start daarna:

```bat
.venv\Scripts\activate
python main.py
```

#### macOS

```bash
./setup_macos.sh            # installeert FFmpeg via Homebrew, maakt .venv aan
source .venv/bin/activate
python main.py
```

Alternatief op elk platform: `python install.py` installeert de Python-pakketten en probeert FFmpeg te
installeren. `pip install .` installeert het commando `viautu-studio`.

## Gebruik

1. **Open** een video (of sleep hem op het venster). De analyse start vanzelf en past de aanbevolen
   instellingen toe.
2. Lees het tabblad **Diagnose** en luister: druk op de **spatiebalk**, en wissel met **A** (origineel) en **B** (verbeterd).
   Sleep het previewvenster over de golfvorm om een ander stuk te horen.
3. Optioneel: klik op **✦ AI-afstemming**, of pas modules aan op het tabblad **Keten** en in de EQ-grafiek.
4. Klik op **Exporteren**. Het resultaat komt naast het origineel als `…_verbeterd.mp4`.

Voor veel bestanden gebruik je het tabblad **Batch** (of *Bestand → Map aan batch toevoegen*).

| Sneltoets | Actie |
|---|---|
| Ctrl+O / Ctrl+E | Openen / exporteren |
| Ctrl+R / Ctrl+Shift+R | Opnieuw analyseren / AI-afstemming |
| Spatie, A, B | Afspelen/pauzeren, origineel, verbeterd |
| F5 | Preview opnieuw renderen |
| Ctrl+1 … 5 | Tabbladen |
| F1 | Alle sneltoetsen |

## Hoe de analyse beslist

| Meting | Beslissing |
|---|---|
| Actief spraakniveau (alleen spraakdelen, volgens ITU P.56) | Versterking naar ongeveer −24 dBFS, daarna eindnormalisatie naar −16 LUFS |
| Signaal/ruis, codec-bitrate, digitaal stille pauzes | Ruisonderdrukking uit, spectraal, neuraal of beide, plus een expander als ruis hoorbaar is |
| Spectrum t.o.v. het ANSI S3.5-spraakspectrum | Presence-boost waar medeklinkers ontbreken, correctie waar het boemt of modderig klinkt |
| Werkelijke bandbreedte (bijv. 8 kHz-bronnen stoppen bij 4 kHz) | De EQ blijft binnen de band waar echt signaal zit |
| Grondtoon (laagste stem) | Laagafsnijding er net onder: haalt dreun weg zonder stemmen dun te maken |
| Netbrom op 50/60 Hz | Notch-filters op de brom en zijn harmonischen |
| Knallen boven de spraakpieken | Plafond van de piekbegrenzer, zodat de leveler de stemmen niet wegdrukt |
| Volumeverschil tussen stemmen | Compressorratio en leveler-sterkte. Stiltes onder het ruisniveau worden niet opgepompt |
| Clipping | Declipper |

De **AI-afstemming** zoekt rond dat startpunt: ruisonderdrukking, presence, modder/body-correctie en
dynamiek. DNSMOS voorspelt hoe luisteraars de *kwaliteit* beoordelen. Dat hangt samen met verstaanbaarheid,
maar is niet hetzelfde. Daarom mag de AI de presence-boost met hooguit 40% verlagen, en neemt hij alleen
wijzigingen over die de score met minstens 0,03 verbeteren (kleinere verschillen zijn meetruis). De scores
worden gemiddeld over meerdere frame-uitlijningen, omdat één DNSMOS-meting tot ±0,2 kan afwijken.

Eerlijke grenzen: ontbrekende frequenties (bijv. alles boven 4 kHz in een 8 kHz-opname) zijn niet terug te
halen. Sterke galm en zwaar vervormd geluid zijn ook niet volledig te herstellen.

## Ontwikkeling

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # ~470 tests, zonder scherm
python -m pyflakes viautu tests tools packaging main.py install.py
python tools/make_demo.py demo.mp4   # synthetische "slechte opname" voor tests en screenshots
python packaging/build.py            # installatieprogramma's voor dit platform (zie packaging/README.md)
```

De demo-generator maakt met FFmpeg's `flite` twee synthetische stemmen (één luid, één veraf). Het geluid wordt
zacht en dof gemaakt, er komen ruis en een deurklap bij, en het wordt gecodeerd op 8 kHz / 16 kbit/s. De tests
controleren dat de analyse elk van die problemen terugvindt. CI draait op GitHub Actions: `ci.yml` (lint en
tests) en `release.yml` (installatieprogramma's voor alle platforms).

## Steun dit project

ViAuTu Studio is gratis. Heb je er iets aan, dan kun je
[een kop koffie voor me kopen op Ko-fi](https://ko-fi.com/tropdilee). Daarmee blijf ik wakker op de nachten
dat ik niet kan stoppen en het gewoon werkend moet horen. Steun geeft geen extra functies: alles blijft
gratis voor iedereen. In de app vind je dezelfde link via Help → Over ViAuTu Studio.

## Licenties en dank

ViAuTu Studio is vrije software onder de **GNU General Public License v3.0 of later** (zie [LICENSE](LICENSE)).

Gebouwd op [FFmpeg](https://ffmpeg.org), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper, Silero VAD), [NumPy](https://numpy.org)
en [ONNX Runtime](https://onnxruntime.ai). Meegeleverde modellen: RNNoise (Xiph, BSD-3-Clause),
RNNoise-modellen van Gregor Richards en DNSMOS P.835 (© Microsoft, CC BY 4.0). Zie
[viautu/models/README.md](viautu/models/README.md).
