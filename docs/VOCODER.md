# Vocoder: N8schicht-Vocoder (Software) oder USB-Stick

DMR überträgt Sprache als **AMBE+2** (3600 bit/s mit Fehlerschutz, 2450 bit/s Sprache, 20-ms-Rahmen). Für den Übergang zu FRN (GSM) und Zello (Opus) muss N8 Crosslink AMBE+2 **dekodieren** (DMR → FRN/Zello) und **kodieren** (FRN/Zello → DMR). Die Betriebsart wählst du im **Adminportal → 🎛️ Vocoder** (oder im Installer, Schritt 8).

| Betriebsart | Wann | Einstellungen |
|---|---|---|
| 🧠 **N8schicht-Vocoder** (Standard) | keine Zusatzhardware | Klang-Einstellungen im Popup (unten) |
| 🔌 **USB-Stick** | ThumbDV, DVstick 30, DV3000 am selben Rechner | Gerät (`/dev/ttyUSB0` oder `/dev/serial/by-id/…`), Baudrate (460800 bzw. 230400 beim DV3000-Hat) |
| 🌐 **AMBEserver** | AMBE3000 hängt an einem anderen Rechner | Adresse/Port (Standard 2460) |
| 🧪 **Test** | nur Verbindungen testen | DMR-Audio ist stumm |

Nach *Speichern & neu starten* startet die Bridge neu. **🧪 Vocoder testen** schickt einen 1-kHz-Ton über 25 Rahmen durch Encoder und Decoder und zeigt Laufzeit je Rahmen und die Frequenz, die herauskommt.

---

## 🧠 Der N8schicht-Vocoder

Ein **Fork des Software-Codecs aus [DroidStar](https://github.com/nostar/DroidStar)** von Doug McLain (Verzeichnis `mbe/`, C-Schnittstelle `ambe2.h`, Lizenz GPL-3.0-or-later). Die Quellen liegen im Repository unter [`third_party/n8schicht-vocoder/`](../third_party/n8schicht-vocoder/) – mit Herkunft (Commit), Lizenz und allen Änderungen.

**Was der Fork gegenüber DroidStar ändert**

| Änderung | Warum |
|---|---|
| **Eigene Klang-Abstimmung „N8schicht“** (gemessen, s. u.) | bessere Verständlichkeit, weniger „komprimierter“ Klang, glatter Frequenzgang bis zur AMBE-Grenze |
| **Höhen-Ergänzung 3,65–4 kHz** (in der Bridge) | AMBE+2 endet bei ≈ 3,65 kHz; das Band bis 4 kHz wird ergänzt → mehr „Luft“ bei s, z, f |
| Kein Qt nötig, **32-Bit-ARM** (Raspberry Pi OS armhf, Tinker Board) | die 128-Bit-Multiplikation hat jetzt einen portablen Weg für alle Compiler ohne `__int128` (bitgleich geprüft) |
| `ambe2_version()` vorhanden | war im Original nur deklariert |
| **Eigener Prozess** (seit 1.40.0 `lib/n8vocoder-worker` in Rust, sonst `n8crosslink.ambe_worker`) | stürzt der Vocoder ab, startet nur der Vocoder-Prozess neu – die Bridge läuft weiter |
| **Rust-Port** (seit 2.0.0) | ein Programm ohne Python, 0,7 statt 15 MB Speicher, ≈ 35 % weniger CPU je Rahmen, bitgleich zur C++-Fassung |
| **Encoder-Nachlauf** | der Encoder gibt 2 Rahmen (40 ms) verzögert aus; am Ende jedes Durchgangs werden 2 Stille-Rahmen nachgeschoben, damit nach DMR nichts abgeschnitten wird |
| Rücksetzen je Durchgang | Encoder/Decoder beginnen jede Übertragung sauber |
| Klang live einstellbar | Regler im Popup wirken sofort, ohne Neustart |
| **Schnellerer, schlankerer Encoder** (seit 1.1.0) | ca. 28 % weniger Rechenzeit und ein Bruchteil des Speichers (Details unten), Sprachqualität gleich (PESQ 2,913 statt 2,894) |

**Einrichten:** Installer und Update kopieren den fertigen **Rust-Worker** `/opt/n8crosslink/lib/n8vocoder-worker` (root, 755) und bauen die C++-Bibliothek mit `g++` direkt aus dem Repository (kein Download): `/opt/n8crosslink/lib/libn8vocoder.so` (root, 644, Rückfall). Neu eingerichtet wird nur, wenn sich Quellen oder fertige Programme geändert haben (Prüfsumme in `libn8vocoder.ref`). Von Hand:

```
sudo /opt/n8crosslink/install.sh --build-vocoder
```

oder **Admin → 🎛️ Vocoder → „🔨 Vocoder bauen / aktualisieren“**. Bauzeit wenige Sekunden auf x86, einige Minuten auf einem Raspberry Pi.

Von Hand testen:
```
cd /opt/n8crosslink && sudo -u n8crosslink venv/bin/python -m n8crosslink.cli vocoder-test --mode n8vocoder
→ OK n8vocoder: 0.4 ms je Rahmen, 1 kHz -> 1004 Hz N8schicht-Vocoder 2.0.0 (Rust)
```


### ⚡ Encoder 1.1.0: Erkenntnisse aus dem Funkgeräte-Vocoder

Für die Funkgeräte-Firmware (N8-OpenGD77, `firmware/n8-vocoder`) wurde der Vocoder so verkleinert, dass er auf einen
Cortex-M4 passt. Was davon auch auf PC und Raspberry Pi hilft, steckt seit 1.1.0 hier im Encoder:

- **Pitch-Netz beschnitten:** Die erste Schicht liest nur noch die 92 wichtigsten der 1830 Eingänge (76 Merkmale) statt
  aller. Das Netz schrumpft von 290 KB auf wenige KB.
- **Analysefenster** ohne 2 × 163 KB Tabellen: Die Gewichte je Harmonischer werden bei Bedarf gerechnet.
- **Formbasis** nur für die gerade gebrauchte Harmonischenzahl (statt 144 KB für alle).
- **Pitch-Tracker:** Übergangskosten nach Abstand (120 statt 14.400 Werte) und eine exakt beschnittene Viterbi-Suche.

Gemessen auf 15 Testdateien (Deutsch, Englisch, Ziffern), x86:

| | 1.0.0 | 1.1.0 |
|---|---|---|
| Encoder je Rahmen | 235 µs | 169 µs |
| Decoder je Rahmen | 20 µs | 20 µs (unverändert, gleiche Ausgabe) |
| PESQ-NB | 2,894 | 2,913 |

Der Encoder liefert dadurch etwas andere Bits als 1.0.0 (die Pitch-Wahl stimmt in 83 % der Rahmen überein), klingt aber
mindestens gleich gut. Der Decoder ist unverändert.

---

## 🎚️ Klang-Einstellungen (Popup)

Im Vocoder-Bereich auf der Karte **N8schicht-Vocoder** auf **„🎚️ Klang-Einstellungen“** klicken. Das Popup zeigt:

* **Grundabstimmung:** ⭐ *N8schicht* (verständlich, Standard) oder *DroidStar-Original*.
* **Regler** für jede Einstellung – mit Erklärung und den Werten beider Grundabstimmungen. Geänderte Werte sind gelb markiert. Ist der N8schicht-Vocoder aktiv, wirkt jede Änderung **sofort** im laufenden Betrieb.
* **Probehören:** einen Testsatz (Standard oder eigener Text, gesprochen mit espeak-ng) oder **eine eigene WAV-Datei** einmal durch Encoder → Decoder schicken. Du hörst **Eingang und Ausgang** nebeneinander und siehst die Messwerte: Bandbreite, Abweichung je Frequenzband (grün ≤ 3 dB, gelb ≤ 8 dB, rot darüber), Pegel und Laufzeit. Das Probehören läuft in einem eigenen Vocoder-Prozess und stört den Betrieb nicht.
* **↺ Eigene Werte löschen** setzt alles auf die gewählte Grundabstimmung zurück.

### Was jeder Regler verändert

**🔊 Decoder – DMR → FRN / Zello (was man hört)**

| Regler | DroidStar | N8schicht | Wirkung |
|---|---|---|---|
| Lautstärke (Ausgang) | 2,07 | **2,20** | Verstärkung aller Obertöne. Zu hoch = Übersteuerung (der weiche Begrenzer greift), zu niedrig = leise |
| Kompressor (Frame-Limiter) | an | **aus** | Drückt laute Rahmen zusammen (ab ≈ 78 dB Rahmenpegel, Verhältnis 0,3). **An = „komprimierter“, gepresster Klang**; aus = natürliche Dynamik. Übersteuerung verhindert weiterhin der weiche Begrenzer |
| Höhen anheben (Brillanz) | 0,50 | **0,90** | Hebt die oberen Obertöne an. Mit 0,8 bleibt der Frequenzgang bis ≈ 3,65 kHz innerhalb ±1 dB; mehr = heller/schärfer (N8schicht seit 1.9.1: 0,9) |
| Höhen ab (Anteil der Obertöne) | 0,66 | **0,60** | Ab welchem Teil der Obertöne die Anhebung beginnt |
| Klarheit (Formantverstärkung) | 0,61 | **0,65** | Betont die Formanten (Vokalklang). 0 = dumpf, viel = scharf/blechern |
| Tonhöhen-Übergang (Samples) | 160 | **120** | Interpolation der Grundfrequenz zwischen zwei Rahmen (160 Samples = 20 ms). Kürzer = die Sprachmelodie wird schneller nachgeführt → natürlicher, verständlicher |
| Lautstärke-Übergang (Samples) | 160 | 160 | Interpolation der Obertonpegel zwischen zwei Rahmen. Kürzer klingt härter (gemessen schlechter) |
| Übergang stimmhaft → stimmlos | 50 | **80** | Wie weich ein Oberton ausblendet, wenn er stimmlos wird (Vokal → „s“). Länger = weichere, natürlichere Übergänge |
| Übergang stimmlos → stimmhaft | 90 | 90 | Wie weich ein Oberton einblendet |
| Phasenstreuung | 0,30 | 0,30 | Wenig = „summend/brummig“, viel = rau |
| Zischlaute / Rauschanteil | 0,85 | 0,85 | Pegel der stimmlosen Anteile (s, f, sch, t). Höher = deutlichere Konsonanten, aber mehr Rauschen |
| Komfortrauschen bei Ausfall | 1,0 | 1,0 | Leises Rauschen statt harter Stille, wenn Rahmen wegen Funkfehlern ausfallen |
| Fehlerrahmen überbrücken | 3 | **4** | So viele kaputte Rahmen werden durch Wiederholen überbrückt, danach stumm |

**✨ Nachbearbeitung (in der Bridge)**

| Regler | DroidStar | N8schicht | Wirkung |
|---|---|---|---|
| Höhen-Ergänzung 3,65–4 kHz (dB) | aus (−40) | **0** | Füllt das Band oberhalb der AMBE-Grenze bis 4 kHz mit Rauschen, das der Hüllkurve des Bands 3,0–3,65 kHz folgt und zur Obergrenze ausblendet. Mehr „Luft“ bei Zischlauten. −40 = aus |

**🎚️ Vor dem Encoder – Quelle aufbereiten (seit 1.24.0)**

| Regler | DroidStar | N8schicht | Wirkung |
|---|---|---|---|
| Mitten anheben (dB, um 2,2 kHz) | 0 | **+2** | Präsenz-Glocke vor dem Kodieren – Stimmen werden im DMR deutlicher, ohne lauter zu werden |
| Höhen anheben (dB, ab 2,8 kHz) | 0 | **+4** | Kuhschwanz vor dem Kodieren – Konsonanten und Zischlaute kommen klarer durch den AMBE+2. Zu viel = scharf |

Danach sitzt ein **Limiter bei −1 dBFS** (sofortiges Ansprechen, weiche Kennlinie): die Anhebung kann nicht übersteuern. Die Stufe wirkt
für jeden Vocoder (N8schicht, USB-Stick, AMBEserver) und auch im Probehören.

**🎙️ Encoder – FRN / Zello → DMR (was ins DMR geht)**

| Regler | DroidStar | N8schicht | Wirkung |
|---|---|---|---|
| Tiefen-Filter (Hz) | 135 | **160** | Entfernt Brummen/Rumpeln vor dem Kodieren. Höher = dünner, aber bei verbrummten FRN-Stationen klarer (bis 1.39: 150) |
| Rauschsperre (dBFS) | −70 | −70 | Leisere Rahmen werden als Stille gesendet. Höher = mehr Rauschunterdrückung, aber leise Silben können verschwinden |
| Glättung (vorheriger Rahmen) | 0,05 | 0,05 | Mischt die Pegel des vorigen Rahmens bei – ruhiger, aber verwaschener |
| Glättung (nächster Rahmen) | 0 | **0,10** | Mischt die Pegel des folgenden Rahmens bei (der Encoder sieht 2 Rahmen voraus) – weniger Flattern (seit 1.40.0) |
| Stimmhaft/stimmlos beruhigen | 0 | **0,30** | Ein Band wechselt erst bei deutlicher Entscheidung zwischen stimmhaft und stimmlos – weniger Knarzen und Rauschfahnen in Vokalen (seit 1.40.0) |

![Encoder-Regler mit den Grundwerten von 1.40.0](screenshots/admin-vocoder-encoder.png)

Ohne eigenen Regler setzt die Abstimmung N8schicht seit 1.40.0 außerdem `pitch_jump_cost` 0,90 → **1,08** (Tonhöhe springt
seltener) und `pitch_net_weight` 0,10 → **0,08** (Pitch-Netz etwas weniger gewichtet). Herleitung im Abschnitt „Encoder-Abstimmung 1.40.0“.

Gespeichert wird in der Datenbank (`vocoder.n8vocoder_profile`, `vocoder.n8vocoder_options`), also auch im verschlüsselten Backup.

---

## 🦀 Rust-Vocoder (seit 1.40.0)

Der N8schicht-Vocoder ist nach **Rust** übersetzt (`third_party/n8schicht-vocoder/rust`, Version 2.0.0). Die Bridge startet
jetzt **`lib/n8vocoder-worker`** – ein einzelnes, statisch gebautes Programm ohne Python und ohne Bibliotheken. Es spricht
dasselbe Protokoll wie der bisherige Python-Worker und rechnet **bitgleich** zur C++-Fassung: dieselben DMR-Rahmen, dieselben
Samples (geprüft mit `tests/vocoder/bitexact.py` – Sprachdateien in drei Pegeln, beide Abstimmungen, 40 Zufallseinstellungen
aller Regler, gestörte und zufällige Rahmen). Am Klang ändert der Umzug also nichts; die Klangverbesserung von 1.40.0 kommt
aus der neuen Encoder-Abstimmung (unten) und wirkt genauso mit der C++-Fassung.

| | Python-Worker + C++ (bis 1.39) | **Rust-Worker** |
|---|---|---|
| Speicher des Vocoder-Prozesses | 15 MB | **0,7 MB** |
| Start des Vocoder-Prozesses | 20–28 ms | **1 ms** |
| CPU je Rahmen (Encode + Decode, inkl. Übergabe) | 290–310 µs | **180–200 µs** |
| reiner Encoder je Rahmen (x86) | 154 µs | **138 µs** |
| reiner Decoder je Rahmen (x86) | 21 µs | **19,5 µs** |

Gemessen auf x86 mit 4185 Rahmen (84 s Sprache); ein Rahmen sind 20 ms. Schneller trotz gleicher Rechnung: unabhängige
Summen laufen nebeneinander (z. B. 8 YIN-Verzögerungen gleichzeitig, jede in ihrer eigenen, unveränderten Reihenfolge).

**Installation und Update:** Fertige Programme für **x86_64, aarch64 (Raspberry Pi 4/5 64 Bit) und armv7 (32 Bit)** liegen
im Repository (`third_party/n8schicht-vocoder/prebuilt/`). `install.sh` und das Update kopieren das passende nach
`/opt/n8crosslink/lib/n8vocoder-worker` und prüfen es mit `--version`. Gibt es keins für den Rechner, baut der Installer mit
`cargo`, wenn vorhanden. Die C++-Bibliothek `libn8vocoder.so` wird weiter gebaut (g++) – als **Rückfall**: startet der
Rust-Worker nicht oder antwortet er nicht, nimmt die Bridge automatisch den Python-Worker mit der C++-Bibliothek. Erzwingen
lässt sich der Python-Weg mit `N8X_VOCODER_ENGINE=python`. Welcher läuft, zeigen **Admin → 🎛️ Vocoder** („Rust-Worker“) und
**Netze → Vocoder** (Zeile „Programm“).

![Vocoder-Karte mit Rust-Worker](screenshots/netze-vocoder-rust.png)

USB-Stick und AMBEserver sind davon nicht berührt.

---

## 🎯 Encoder-Abstimmung 1.40.0: so nah wie möglich am Original

**Testmaterial** (26 Prüffälle, 8 kHz): 5 deutsche Stimmen (2 Männer, 3 Frauen, piper-Beispielsätze), 4 englische Stimmen
aus LibriSpeech (2 Männer, 2 Frauen), daraus je **laut** (−6 dBFS, Spitzen gesättigt), **leise** (−42 dBFS), **Rauschen**
(12 dB Abstand, 300–3400 Hz), **Fahrgeräusch** (6 dB Abstand, tieffrequent) und ein Satz in **Stimmengewirr** (0 dB).
Weg: Original → Encoder → AMBE+2 → Decoder → Vergleich mit dem Original (zeitlich ausgerichtet, Pegel angeglichen).

**Maße:** PESQ-NB (Qualität, höher besser), ESTOI (Verständlichkeit, höher besser), LSD (Log-Spektraldistanz 100–3600 Hz,
kleiner = näher am Original), MCD (Mel-Cepstral-Distanz, kleiner = Klangfarbe näher am Original).

**Vorgehen:** Encoder-Regler einzeln verstellt (31 Regler, Koordinatensuche) – bewertet mit dem **DroidStar-Decoder**, also
so, wie ein fremder Empfänger (Funkgerät) die Bits hört, nicht nur unser eigener Decoder. Abgestimmt auf den deutschen
Stimmen, **geprüft auf den zurückgehaltenen englischen**. Übernommen wurde nur, was auch dort besser war. Die Decoder-Regler
wurden ebenso durchsucht: dort brachte nichts eine belastbare Verbesserung, die Höreinstellung aus 1.9.1 bleibt.

| Prüffälle | PESQ vorher → nachher | ESTOI vorher → nachher | MCD (dB) vorher → nachher |
|---|---|---|---|
| alle 26 | 2,755 → **2,836** | 0,742 → **0,751** | 8,28 → **7,87** |
| normal (9) | 2,987 → **3,025** | 0,836 → **0,844** | 6,91 → **6,67** |
| laut (4) | 2,766 → **2,789** | 0,796 → **0,808** | 8,44 → **8,00** |
| leise (4) | 2,944 → **3,065** | 0,821 → **0,824** | 6,93 → **6,68** |
| Rauschen + Stimmengewirr (5) | 2,373 → **2,502** | 0,563 → **0,575** | 10,15 → **9,59** |
| Fahrgeräusch (4) | 2,509 → **2,646** | 0,623 → **0,632** | 10,24 → **9,47** |
| Männer (12) | 2,698 → **2,824** | 0,726 → **0,736** | 8,62 → **8,01** |
| Frauen (13) | 2,862 → **2,897** | 0,771 → **0,774** | 7,82 → **7,62** |
| zurückgehalten, Englisch (11) | 2,638 → **2,730** | 0,709 → **0,716** | 8,78 → **8,28** |
| mit DroidStar-Decoder (wie ein Funkgerät), alle 26 | 2,665 → **2,786** | 0,738 → **0,750** | 8,14 → **7,69** |

LSD bleibt gleich (4,83 → 4,85 dB). Den größten Anteil hat **„Stimmhaft/stimmlos beruhigen“** (PESQ +0,10, ESTOI +0,011):
ohne Hysterese kippen einzelne Bänder von Rahmen zu Rahmen zwischen Oberton und Rauschen, das klingt rau.

**Nachmessen:** `tools/vocoder_eval.py` (Aufnahmen in `tests/audio/eval`: Thorsten CC0, LibriSpeech CC BY 4.0; die Varianten
erzeugt das Werkzeug selbst). Mit `--dir` eigene Aufnahmen, mit `--set enc.voicing_hysteresis=0` einzelne Regler:

```
venv/bin/pip install pesq pystoi scipy
venv/bin/python tools/vocoder_eval.py
→ N8schicht-Vocoder 2.0.0 … – 20 Prüffälle aus 4 Aufnahmen
  n8schicht  PESQ 2.794  ESTOI 0.730  LSD 4.96 dB  MCD 8.17 dB      (1.39: PESQ 2.685, ESTOI 0.724, MCD 8.64)
  droidstar  PESQ 2.652  ESTOI 0.719  LSD 4.93 dB  MCD 8.47 dB
```

**Hinweis zur Anhebung vor dem Encoder** (Mitten +2 dB, Höhen +4 dB, seit 1.24.0): Sie macht das DMR-Signal absichtlich heller.
Gegen das Original gemessen ändert sie PESQ und ESTOI nicht (2,831 → 2,829), entfernt den Klang aber spektral etwas vom
Original (MCD 7,85 → 9,28 dB). Sie bleibt eingeschaltet, weil sie nach Gehör im Funk verständlicher war; wer es möglichst
originalgetreu will, stellt beide Regler auf 0.

---

## 📏 Wie gemessen wurde

**Messlatte:** FRN liefert 8000 Hz Abtastrate. Damit ist **4000 Hz** der höchste mögliche Ton (halbe Abtastrate). Ziel: möglichst viel vom Band 0–4000 Hz erhalten und dabei verständlich bleiben.

* **Testmaterial:** 35 deutsche Sätze (Funkbetrieb, Zahlen, Zischlaute, Buchstabieren), gesprochen von 7 Stimmen (6 natürliche Diphon-Stimmen männlich/weiblich, 1 Formant-Stimme), −20 dBFS, 8 kHz.
* **Weg:** Eingang → Encoder → AMBE+2 → Decoder → Ausgang, zeitlich ausgerichtet.
* **Maße:** **ESTOI** (Verständlichkeit, 0–1), **PESQ-NB** (Sprachqualität, 1–4,5), Abweichung je Frequenzband, Bandbreite (bis wohin der Ausgang höchstens 6 dB unter dem Eingang bleibt).
* Jeder Regler wurde einzeln verändert und auf zwei getrennten Stimmgruppen geprüft; übernommen wurde nur, was auf **beiden** Gruppen besser war (kein Überanpassen an einzelne Sätze). Danach Gegenprobe mit Bitfehlern (2 % wie bei schwachem Signal).

| | DroidStar-Original | **N8schicht** |
|---|---|---|
| Verständlichkeit ESTOI (alle 35 Sätze) | 0,777 | **0,790** |
| Sprachqualität PESQ-NB | 2,78 | **2,85** |
| ESTOI mit 2 % Bitfehlern (jeder 2. Satz) | 0,751 | **0,768** |
| Frequenzgang 3,5–3,8 kHz (natürliche Stimmen) | −1,9 dB | **+1,0 dB** |
| Frequenzgang 3,8–4,0 kHz | −20,4 dB | **−2,4 dB** |
| Pegel (Eingang −20 dBFS) | −20 dBFS | −20 dBFS |

**Nachschärfung in 1.9.1:** Im Livebetrieb wurde die gemessene Abstimmung nach Gehör nachgestellt und als neuer Standard übernommen: Lautstärke 2,07 → 2,20, Höhen anheben 0,80 → 0,90, Höhen ab 0,66 → 0,60, Klarheit 0,61 → 0,65, Fehlerrahmen überbrücken 3 → 4, Tiefen-Filter 135 → 150 Hz. Die Tabelle oben zeigt die Messung der Abstimmung aus 1.6.0; mit `tools/vocoder_test.py --compare` lässt sich die aktuelle Abstimmung jederzeit selbst nachmessen.

Die größten Gewinne brachten: **Kompressor aus** (genau der „komprimierte“ Klang), **schnellere Tonhöhen-Interpolation** und **weicherer Übergang stimmhaft → stimmlos**. Bei einzelnen Sätzen kann das Ergebnis anders ausfallen – deshalb gibt es das Probehören mit eigenen Aufnahmen.

**Grenze von AMBE+2:** Der Codec überträgt Obertöne nur bis ≈ 3,65–3,7 kHz. Was darüber lag, ist nach DMR nicht mehr im Signal; die Höhen-Ergänzung stellt dort einen passenden Rauschanteil her – echte Information kommt nicht zurück.

---

## 🧪 Selbst testen: Eingang gegen Ausgang

Das Werkzeug [`tools/vocoder_test.py`](../tools/vocoder_test.py) schickt WAV-Dateien durch den N8schicht-Vocoder, misst und schreibt die Ergebnisse als WAV:

```
cd /opt/n8crosslink
# mitgelieferte Testsätze (tests/audio/*.wav), N8schicht gegen DroidStar:
sudo -u n8crosslink venv/bin/python tools/vocoder_test.py --compare
# eigene Aufnahme, Ergebnisse als WAV nach /tmp/vt:
sudo -u n8crosslink venv/bin/python tools/vocoder_test.py /pfad/aufnahme.wav --compare --out /tmp/vt
# einzelne Regler ausprobieren:
sudo -u n8crosslink venv/bin/python tools/vocoder_test.py aufnahme.wav --set dec.output_gain=1.6 --set post.bwe_db=-40
```

WAV-Dateien in jedem Format (8–32 Bit, mono/stereo, jede Abtastrate) werden auf 8 kHz mono umgerechnet. Am aussagekräftigsten sind **echte Aufnahmen aus FRN** (z. B. mit dem FRN-Client mitgeschnitten). ESTOI/PESQ werden angezeigt, wenn die Python-Pakete `pystoi` und `pesq` installiert sind (`venv/bin/pip install pystoi pesq`); Bandbreite, Bänder und Pegel immer.

Automatische Tests: `tests/test_vocoder.py` (Ton 1 kHz, Stille-Rahmen, Bitfehler ohne Übersteuerung, Regler live, Absturz und Neustart des Vocoder-Prozesses, Rust- gegen Python-Worker bitgleich, Rückfall auf Python), `tests/vocoder/bitexact.py` (Rust gegen C++), `tests/vocoder/check_prebuilt.py` (fertige Programme passen zum Quelltext) und `tests/sim_e2e.py` mit `N8X_SIM_VOCODER=n8vocoder`.

---

## 🔄 Aktualisieren des Forks (für Entwickler)

`tools/update_n8vocoder.sh <commit>` holt einen neuen Stand von DroidStar, übernimmt die Codec-Dateien nach `third_party/n8schicht-vocoder/src`, spielt die N8-Änderungen wieder ein und prüft mit einem Testbau. Danach Tests laufen lassen und `VERSION` erhöhen.

---

## md380-emu (bis 1.3) wurde entfernt

Beim Update werden alte Einstellungen (md380-emu, „DroidStar“ aus 1.4/1.5) automatisch auf den N8schicht-Vocoder umgestellt; md380-emu wird deinstalliert (Dienst, Paket, `/opt/md380-emu`, sudo-Freigaben). Die DVSwitch-Paketquelle bleibt nur, wenn noch andere DVSwitch-Pakete installiert sind; `qemu-user-static` bleibt (`sudo apt purge qemu-user-static binfmt-support` zum Entfernen).

## 🔌 USB-Stick

* Der Dienstbenutzer `n8crosslink` ist in der Gruppe `dialout` – ein zusätzlicher AMBEserver ist **nicht** nötig.
* Stabilen Gerätenamen verwenden: **🔍 USB-Geräte suchen** schlägt `/dev/serial/by-id/…` vor.
* Beim Start sendet die Bridge Reset, Rate 33, Produkt-ID und Version; Gerät und Firmware erscheinen unter *Netze → Vocoder*.
* Nach einem Timeout werden offene Anfragen verworfen und der Stick neu synchronisiert.
* Der Original-Chip von DVSI klingt am natürlichsten – wer höchste Qualität will, nimmt den Stick.

## 🌐 AMBEserver

AMBE3000-Paketprotokoll über UDP. Weil es keine Sequenznummern hat, arbeitet N8 Crosslink **im Lockstep** (immer nur eine Anfrage unterwegs), öffnet nach jedem Timeout einen **neuen UDP-Socket** (verspätete Antworten können keinem falschen Rahmen zugeordnet werden) und wiederholt ein verlorenes Paket einmal. *Antwortzeit je Rahmen* (Standard 300 ms) ist einstellbar.

## 🐕 Watchdog

Antwortet der Vocoder länger als *Watchdog: neu öffnen nach* (Standard 20 s) nicht, öffnet die Bridge ihn komplett neu. Beim N8schicht-Vocoder startet zusätzlich der Vocoder-Prozess sofort neu, wenn er abstürzt oder hängt (Zähler „Neustarts“). *Netze → Vocoder* zeigt Encode, Decode, **Fehlrahmen** (Rahmen, die der Decoder wegen Bitfehlern überbrücken musste – ein Maß für die Funkqualität), Timeouts und Neustarts.

## Pegel

Unter *Vocoder* gibt es zusätzlich Pegel vor dem Kodieren und nach dem Dekodieren (dB), und pro Netz RX/TX-Pegel (FRN, DMR, Zello).
