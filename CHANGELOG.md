# Changelog

Alle Änderungen an N8 Crosslink. Versionierung nach [SemVer](https://semver.org/lang/de/).

## [1.40.2] – 2026-12-07

### ⬆️ Update-Fenster: kein falsches „zurückgenommen“ mehr

**Was behoben ist**
- Das Update-Fenster meldete seit einigen Versionen bei „Weboberfläche wird geprüft“ **„Das Update wurde zurückgenommen“**, obwohl
  das Update danach drauf war. Ursache: Das Fenster wartete nur **20 Sekunden** auf den Neustart. Dauert das Einspielen länger (Pakete,
  Vocoder), lief zu dem Zeitpunkt noch die alte Version – und das wurde als Rücknahme gedeutet.
- Jetzt wartet das Fenster, bis der Dienst wirklich neu gestartet ist, die neue Version meldet oder das Update-Skript sein Ergebnis
  geschrieben hat. „Zurückgenommen“ steht nur noch da, wenn das Update-Skript das für **diesen** Lauf auch so festgehalten hat.
  Ist noch nichts entschieden, heißt es „Das Update läuft noch …“ statt einer falschen Fehlermeldung.
- Gut zu wissen: Eine echte Rücknahme setzt nur das **Programm** zurück. Der Datenordner (`data/`, Datenbank mit allen Einstellungen)
  wird beim Update und bei der Rücknahme nie angefasst.

| | Vorher | Nachher |
|---|---|---|
| Einspielen dauert > 20 s | „zurückgenommen“ (falsch) | wartet auf Neustart bzw. Ergebnis, dann „Update installiert“ |
| Ergebnis noch offen | „zurückgenommen“ | „Das Update läuft noch …“ |
| Echte Rücknahme | „zurückgenommen“ | unverändert „zurückgenommen“ mit Meldung |

**Technik**
- N8 Kit 1.8.0 (`web/static/n8-kit.js`, `N8Kit.update.run`) – gleiche Änderung gehört in die anderen N8-Systeme.

## [1.40.1] – 2026-12-07

### 💾 Speichern wird nachgelesen – nichts geht mehr still verloren

**Was neu ist**
- Nach jedem **💾 Speichern** liest N8 Crosslink die Werte **sofort frisch aus der Datenbankdatei** (eigene Verbindung, auch verschlüsselt)
  und vergleicht sie. Fehlt etwas, gibt es **kein „✅ Gespeichert“** mehr, sondern eine klare Meldung: welche Felder, welche Datei,
  was zu tun ist. Der Fehler steht als roter Balken über dem Formular, bis wieder gespeichert wird, und im Ereignisprotokoll.
- Meldet die Datenbank beim Schreiben einen Fehler (z. B. „attempt to write a readonly database“), kommt er jetzt ins Webinterface.
- **Unbekannte Bereiche werden nicht mehr still verworfen.** Typischer Fall: nach einem Update ist die Seite schon neu (z. B. 🚪 Raum 2),
  der Dienst läuft aber noch in der alten Version – jetzt heißt es „Unbekannter Bereich … – Dienst neu starten“.
- Nach dem Speichern zeigt das Formular, **was wirklich in der Datenbank steht** (vorher blieben die getippten Werte stehen, auch wenn
  nichts gespeichert war – das fiel erst nach einem Neustart auf).

| | Vorher | Nachher |
|---|---|---|
| Speichern scheitert in der Datenbank | Toast 2,8 s, Werte blieben im Formular | Roter Balken mit Ursache, Eintrag im Ereignisprotokoll |
| Wert kommt nicht in der Datei an | „✅ Gespeichert“ – weg nach Neustart | „Nicht gespeichert: …“ mit den betroffenen Feldern |
| Neue Seite, alter Dienst | still verworfen | „Unbekannter Bereich … – Dienst neu starten“ |

- Doku: [docs/FEHLERSUCHE.md](docs/FEHLERSUCHE.md) „Einstellungen sind nach einem Neustart wieder weg“.
- Tests: `tests/test_save_verify.py`.

## [1.40.0] – 2026-12-06

### 🦀 Vocoder in Rust – schlanker, schneller, und gemessen näher am Original

**Was neu ist**
- Der **N8schicht-Vocoder läuft jetzt als Rust-Programm** (`lib/n8vocoder-worker`, Vocoder 2.0.0). Kein Python-Prozess mehr für
  den Codec: ein einziges, statisch gebautes Programm. Es rechnet **bitgleich** zur bisherigen C++-Fassung – dieselben DMR-Rahmen,
  dieselben Samples. Der Umzug selbst ändert also nichts am Klang.
- **Neue Encoder-Abstimmung „N8schicht“** (FRN/Zello → DMR), gemessen an 26 Prüffällen: Männer- und Frauenstimmen (Deutsch, Englisch),
  laut, leise, mit Rauschen, Fahrgeräusch und Stimmengewirr. Das DMR-Signal kommt **näher am Original** an – auch bei Empfängern
  mit anderem Decoder (Funkgeräte).
- Zwei neue Regler im Klang-Popup: **Glättung (nächster Rahmen)** und **Stimmhaft/stimmlos beruhigen**.
- Admin → 🎛️ Vocoder und Netze → Vocoder zeigen, welches **Programm** läuft („Rust-Worker“).

**⚡ Rust-Worker gegen Python-Worker**

| | Vorher (Python + C++) | Nachher (Rust) |
|---|---|---|
| Speicher des Vocoder-Prozesses | 15 MB | **0,7 MB** |
| Start des Vocoder-Prozesses | 20–28 ms | **1 ms** |
| CPU je Rahmen (Encode + Decode inkl. Übergabe) | 290–310 µs | **180–200 µs** |
| reiner Encoder / Decoder je Rahmen (x86) | 154 / 21 µs | **138 / 19,5 µs** |

**🎯 Klang: Encoder-Abstimmung vorher → nachher** (PESQ-NB höher = besser, ESTOI höher = verständlicher, MCD kleiner = Klangfarbe näher am Original)

| Prüffälle | PESQ | ESTOI | MCD (dB) |
|---|---|---|---|
| alle 26 | 2,755 → **2,836** | 0,742 → **0,751** | 8,28 → **7,87** |
| normal | 2,987 → **3,025** | 0,836 → **0,844** | 6,91 → **6,67** |
| laut | 2,766 → **2,789** | 0,796 → **0,808** | 8,44 → **8,00** |
| leise | 2,944 → **3,065** | 0,821 → **0,824** | 6,93 → **6,68** |
| Rauschen + Stimmengewirr | 2,373 → **2,502** | 0,563 → **0,575** | 10,15 → **9,59** |
| Fahrgeräusch | 2,509 → **2,646** | 0,623 → **0,632** | 10,24 → **9,47** |
| Männer / Frauen (PESQ) | 2,698 → **2,824** / 2,862 → **2,897** | | |
| zurückgehaltene Dateien (nicht zum Abstimmen benutzt) | 2,638 → **2,730** | 0,709 → **0,716** | 8,78 → **8,28** |
| mit DroidStar-Decoder (wie ein Funkgerät) | 2,665 → **2,786** | 0,738 → **0,750** | 8,14 → **7,69** |

| Encoder-Einstellung | vorher | nachher |
|---|---|---|
| Stimmhaft/stimmlos beruhigen (`voicing_hysteresis`) | 0 | **0,30** |
| Glättung nächster Rahmen (`smooth_next`) | 0 | **0,10** |
| Tiefen-Filter (`highpass_hz`) | 150 Hz | **160 Hz** |
| Tonhöhen-Sprungkosten (`pitch_jump_cost`) | 0,90 | **1,08** |
| Gewicht Pitch-Netz (`pitch_net_weight`) | 0,10 | **0,08** |

Die Decoder-Regler (DMR → FRN/Zello) wurden ebenso durchsucht; nichts war auf den zurückgehaltenen Dateien belastbar besser –
die Höreinstellung aus 1.9.1 bleibt. Eigene Werte im Klang-Popup bleiben erhalten.

**🔧 Installation und Update**
- Fertige Programme für **x86_64, aarch64 und armv7** liegen im Repository (`third_party/n8schicht-vocoder/prebuilt/`). Installer und
  Update kopieren das passende und prüfen es; ohne passendes Programm wird mit `cargo` gebaut, wenn vorhanden.
- Die C++-Bibliothek wird weiter gebaut und ist der **Rückfall**: Startet der Rust-Worker nicht, nimmt die Bridge automatisch den
  Python-Worker (gleicher Klang). Erzwingen mit `N8X_VOCODER_ENGINE=python`. USB-Stick und AMBEserver sind nicht berührt.

**Technik**
- Rust-Port: `third_party/n8schicht-vocoder/rust` (Bibliothek mit derselben C-API `ambe2_*`, Worker, Werkzeug `n8vocoder-tool`);
  Tabellen erzeugt mit `tools/gen_rust_tables.cc`. Unabhängige Summen laufen nebeneinander (8 YIN-Verzögerungen gleichzeitig),
  jede in unveränderter Reihenfolge – deshalb schneller und trotzdem bitgleich.
- Der Rust-Worker stellt SIGSEGV/SIGBUS auf die Standardaktion zurück, damit ein Absturz wie bisher unter System → 💥 Abstürze landet.
- Tests: `tests/vocoder/bitexact.py` (Rust ⇄ C++: Sprachdateien in 3 Pegeln, beide Profile, 40 Zufallseinstellungen, gestörte Rahmen),
  `tests/vocoder/check_prebuilt.py`, `tests/test_vocoder.py` (Rust- ⇄ Python-Worker bitgleich, Rückfall), `tests/sim_e2e.py` 73/73.
- Messwerkzeug `tools/vocoder_eval.py` mit Testaufnahmen in `tests/audio/eval` (Thorsten CC0, LibriSpeech CC BY 4.0).
- Screenshots: `tests/screenshots_vocoder.py`. Doku: [Vocoder → Rust-Vocoder und Encoder-Abstimmung](docs/VOCODER.md).

## [1.39.1] – 2026-12-06

### 🧰 N8 Guard 1.2.1 – Pfade ohne Rücksicht auf Groß-/Kleinschreibung

**Was neu ist**
- `n8_guard.py` ist jetzt **1.2.1** und wieder dieselbe Datei wie im Portal (adn-frn-server 2.79.0), im N8-HotSpot (3.5.2) und
  in den anderen N8-Systemen.
- Die Pfade mit größerer Grenze (`big=…`, seit 1.2) gelten jetzt **ohne Rücksicht auf Groß-/Kleinschreibung**. Das Portal braucht
  das für ActiveSync und EWS (`/Microsoft-Server-ActiveSync`, `/EWS/Exchange.asmx`); für N8 Crosslink ändert sich an den Grenzen nichts.

**Technik**
- Test: `test_big_body_prefix_ignores_case` (`tests/test_n8_guard.py`).
- Doku: [Sicherheit → N8 Guard](docs/SICHERHEIT.md).

## [1.39.0] – 2026-12-06

### 🛡️ Härtung wie im N8-HotSpot – strenge Content-Security-Policy, WebSocket nur von der eigenen Seite

Die Sicherheitsfixes aus N8-HotSpot 3.0–3.5 sind jetzt auch in N8 Crosslink.

**🛡️ Kein Inline-Code mehr – `script-src 'self'`**
- Die Weboberfläche läuft mit einer Content-Security-Policy **ohne `'unsafe-inline'`** für Skripte. Der Browser führt nur noch
  Skripte aus, die als Datei von Crosslink kommen. Sollte jemals HTML in die Seite gelangen (Rufzeichen, Talker Alias,
  Zello-Name), läuft darin enthaltener Code nicht – eine zweite Schutzschicht neben dem Escapen.
- Das Farbschema kam als Inline-Skript in die Seite; jetzt als JSON in `data-theme` an der neuen Datei `static/theme-boot.js`.
  Das Skript am Seitenende (Sprachumschalter, Schlagzeilen) steht in `static/crosslink-boot.js`.
- Avatare und Netz-Logos nutzten `onload`/`onerror` im HTML; jetzt `data-load="ok"` / `data-err="remove"` mit einem
  gemeinsamen Verteiler in `static/crosslink.js`.
- `n8_security.py` bleibt die gemeinsame Datei aller N8-Systeme; Crosslink verschärft die Regel in `web/server.py`.
- Im Browser geprüft: Live, Statistik, Netze und **alle Admin-Seiten** (33 Ansichten) sowie Impressum und Datenschutz ohne
  eine einzige CSP-Meldung.

**🔌 WebSocket nur von der eigenen Seite**
- `/ws` und `/ws/audio` prüfen jetzt den `Origin` des Browsers. Eine **fremde Webseite** wird mit Close-Code **4403** abgewiesen
  (Schutz gegen Cross-Site WebSocket Hijacking). Bisher gab es diese Prüfung in Crosslink gar nicht – das Mithören hing allein
  am SameSite-Cookie. Werkzeuge ohne `Origin` (kein Browser) bekommen nur die öffentliche Sicht ohne IPs und Ports.

**⚡ Live-Meldungen einmal serialisiert, langsame Browser getrennt**
- Jede Live-Meldung wird je Sicht (angemeldet/öffentlich) nur noch **einmal** in JSON verwandelt – nicht für jeden Browser neu.
- Nimmt ein Browser **5 Sekunden** lang nichts ab (hängendes Handy, schlechtes WLAN), wird er getrennt und verbindet sich von
  selbst neu. Gilt für Live-Daten und Mithören.

**📦 Kleinere Anfragen, Portal-Feed nacheinander**
- Größte Anfrage von 64 MB auf **4 MB** gesenkt – auch ohne Längenangabe (chunked) wird mitgezählt. Größer dürfen nur:
  **Backup einspielen** (64 MB), **Vocoder-Vorschau mit WAV** (12 MB) und **Zello-Avatar hochladen** (8 MB).
- Portal-Feed (`/api/n8/feed`): höchstens **256 KB**, Anfragen werden **nacheinander** entschlüsselt (jede kostet ein scrypt
  mit 16 MB Speicher, auch eine mit falschem Schlüssel).

**⚖️ Fußzeile**
- „GitHub·Impressum“ klebte zusammen. Die Links von N8 Legal haben jetzt sauberen Abstand (`footer .n8legal-links`).

**🧰 Gemeinsame Dateien**
- **N8 Guard 1.2** (`n8crosslink/n8_guard.py`, in allen N8-Systemen gleich): neuer Parameter `big` – einzelne Pfade dürfen
  größere Anfragen schicken, alles andere bleibt klein.
- **N8 Admin-Kit** (`scripts/n8-admin.sh`) auf den Stand des N8-HotSpot gebracht: Unter `set -euo pipefail` konnten
  `fix-perms`, Keep-Alive und Absturz-Wächter auf einer frischen Installation still abbrechen (fehlende Unit oder Datei).
  Jetzt abgesichert – wie im Hotspot seit 3.2.1/3.2.2.

**🧪 Tests & Doku**
- Neu `tests/test_hardening_139.py`: CSP-Header `script-src 'self'`, keine Inline-Skripte/-Handler, Theme als `data-theme`,
  WebSocket 4403 von fremder Seite (auch Mithören), eine Live-Meldung = ein `json.dumps`, 413 über 4 MB, Backup weiter
  möglich, Portal-Feed über 256 KB abgewiesen, Abstand in der Fußzeile.
- `tests/test_n8_guard.py`: große Anfragen nur für die genannten Pfade.
- `tests/test_web_security.py`: der Test für den Werks-Login schickt jetzt das aktuelle Passwort mit (seit 1.29.1 Pflicht) –
  er schlug vorher fehl.
- Doku: [Sicherheit](docs/SICHERHEIT.md).

## [1.38.0] – 2026-12-04

### 🚪 Raum 2: zweiter FRN-Raum mit eigener Talkgroup

**Was neu ist**
- Neben der Haupt-Talkgroup (Raum 1) kann N8 Crosslink eine **zweite DMR-Talkgroup** mit einem **zweiten FRN-Raum** verbinden –
  mit einer **eigenen, zweiten FRN-Anmeldung** (Rufzeichen, E-Mail, Passwort, Server, Raum).
- DMR 2 nutzt die **bestehende Verbindung** von Raum 1 zum Master (HBlink4/FreeDMR) – kein zweiter Peer, keine zweite ID nötig.
  Zeitschlitz und Talkgroup sind frei wählbar; Quell-ID 0 übernimmt die von Raum 1.
- **Die Räume sind getrennt:** Was in Raum 2 gesprochen wird, landet nie in Raum 1 und umgekehrt.
- **Beide Räume gleichzeitig:** FRN 1 und FRN 2 laufen parallel. Nur DMR gibt es einmal (eine Verbindung, ein Vocoder):
  spricht Raum 1 gerade über DMR, wartet Raum 2 – im Ereignisprotokoll steht „DMR belegt durch Raum 1“.
- Typischer Einsatz: der **FRN-Parrot** in Raum 2 – auf DMR die Talkgroup von Raum 2 rufen, der Parrot spielt es zurück, und im
  Dashboard sieht man den ganzen Weg live.

| | Vorher | Nachher |
|---|---|---|
| Admin-Menü | FRN, DMR, Zello unter „Netze“ | **1️⃣ Raum 1 · Haupt-TG** (FRN, DMR, Zello) und **2️⃣ Raum 2 · eigene TG** (Überblick, FRN 2, DMR 2) |
| FRN-Anmeldungen | eine | **zwei** (Raum 2 mit eigenem Konto, Passwort anfordern, Raumliste) |
| DMR-Talkgroups | eine | **zwei** auf derselben Master-Verbindung |
| Dashboard | ein Raum | Raum 2 mit eigenen Karten, LEDs, Stationsliste und „+ Raum 2“ bei On Air |
| Routing | eine Matrix | Matrix **je Raum** |
| Schleifenschutz | gesamt | **je Raum**, DMR exklusiv |
| Simulation | 56/56 Prüfungen | **73/73** (Raum 2: Anmeldung, beide Richtungen, Raumtrennung, DMR belegt, beide Räume gleichzeitig) |

**Technik**
- Neu: `Frn2Port`, `Dmr2Port` (hängt an `DmrPort`, gemeinsamer Transport), Sitzungen je Raum im Router (`room_of`, `net_of`),
  Klangaufbereitung je Raum mit eigenem Zustand. Das Passwort von Raum 2 ist wie alle Geheimnisse verschlüsselt und wird nie angezeigt.
- Standard: Raum 2 aus – bestehende Anlagen ändern sich nach dem Update nicht.
- Tests: `tests/test_room2.py`, `tests/sim_e2e.py` Abschnitt F (simulierter zweiter FRN-Server mit Parrot). Simulierter FRN-Server
  beantwortet Pings gedrosselt (vorher stauten sich Antworten und verzögerten TX).
- Demo: `tests/demo_server.py --room2`, Screenshots: `tests/screenshots_room2.py`.
- Doku: [docs/KONFIGURATION.md](docs/KONFIGURATION.md) „🚪 Raum 2“ mit Parrot-Beispiel, Anleitung in allen neun Sprachen (Kapitel 11), neue Screenshots.

## [1.37.0] – 2026-12-03

### ⚡ N8schicht-Vocoder 1.1.0: schnellerer Encoder

- Der **Encoder** des N8schicht-Vocoders braucht rund **28 % weniger Rechenzeit** (x86: 169 statt 235 µs je Rahmen) und
  nur noch einen Bruchteil des Speichers. Die **Sprachqualität bleibt gleich** (PESQ-NB 2,913 statt 2,894 auf 15 Testdateien).
- Die Verbesserungen stammen aus dem Funkgeräte-Vocoder (N8-OpenGD77, `firmware/n8-vocoder`): beschnittenes Pitch-Netz,
  Analysefenster ohne große Tabellen, Formbasis bei Bedarf, schnellerer Pitch-Tracker.
- Der **Decoder** ist unverändert (gleiche Ausgabe, gleiche Geschwindigkeit).
- Nach dem Update baut das Update-Skript die Bibliothek automatisch neu (Quellen geändert).
- Doku: [docs/VOCODER.md](docs/VOCODER.md), Abschnitt „Encoder 1.1.0“.

## [1.36.0] – 2026-12-02

### 🆘 Notzugang vom Portal

**Was neu ist**
- N8 Crosslink nimmt den **Notzugang des N8-Portals** an: einen Admin-Zugang für den Notfall, wenn die eigenen Konten kaputt, vergessen
  oder gesperrt sind. Festgelegt wird er im Portal (adn-frn-server ab 2.71: 🔐 Admin → 👥 Benutzer & Zugang → 🆘 Notzugang).
- Er kommt mit dem **Portal-Feed** – verschlüsselt und signiert mit dem Sync-Schlüssel, nur aus einer gültigen Anfrage des Portals,
  **nur als scrypt-Hash**, nie als Passwort. Jeder Stand trägt eine Revision; nur eine neuere wird übernommen, ein alter Stand hebt
  keinen Widerruf auf. Unvernünftige scrypt-Werte werden abgelehnt.
- **Anmelden** im normalen Anmeldefenster: Scheitert die normale Anmeldung und passen Name und Passwort zum Notzugang, entsteht beim
  ersten Gebrauch ein Superadmin-Konto mit seinem Namen (Anzeigename „🆘 Notzugang“, ohne nutzbares eigenes Passwort). Wo das Superadmin-Passwort verlangt wird, gilt das Passwort des Notzugangs.
- **5 falsche Passwörter in 15 Minuten** sperren den Notzugang 15 Minuten.
- **Widerruf im Portal** löscht das angelegte Konto samt Sitzungen, sobald der neue Stand ankommt.
- Jede Anmeldung und jede Sperre meldet N8 Crosslink mit der nächsten Zusammenfassung (mit Push sofort) ans Portal – dort Protokoll und
  🔔 Sicherheits-Mail an die Admins. Die Rückmeldung erscheint nie öffentlich.

**Neuer Punkt im Adminbereich: 👥 Benutzer & Zugang → 🆘 Notzugang**
- Zeigt, ob ein Notzugang da ist (Konto, wer ihn wann festgelegt hat, wann er ankam), ob er gerade gesperrt ist, und die letzten
  Ereignisse. **„Notzugang vom Portal auf diesem System annehmen“** (Standard: an) lehnt ihn ab; ein angelegtes Konto wird dann gelöscht.

**Technik**
- Neu: `n8crosslink/web/n8_emergency.py` und `web/static/n8-emergency.js` (**N8 Notzugang 1.0**, in allen N8-Repositorys gleich); Zustand unter `n8.emergency` in der Datenbank;
  API `GET/POST /api/admin/emergency`.
- Tests: `tests/test_emergency.py`. Doku: [docs/NOTZUGANG.md](docs/NOTZUGANG.md).

## [1.35.0] – 2026-12-02

### 🔒 Sicherheit verbessert · 🧹 wöchentliche Datenbank-Pflege

- **🧹 Datenbank einmal pro Woche pflegen** (N8 DB-Wartung 1.1, neu in diesem System): Prüfen, Verkleinern (`VACUUM` beim ersten Mal,
  danach `incremental_vacuum`), `ANALYZE`/`PRAGMA optimize`, `-wal` leeren – in der Nacht von Samstag auf Sonntag um 04:00, verpasst
  spätestens nach 8 Tagen. Ergebnis in `dbmaint.json` im Datenordner und im Dienstprotokoll.
- **N8 Guard 1.1:** Auch Anfragen ohne Längenangabe (`Transfer-Encoding: chunked`) werden beim Eintreffen gezählt und über der
  Grenze mit `413` abgewiesen – sie können den Speicher nicht mehr füllen.
- **N8 Admin-Kit angeglichen:** `scripts/n8-admin.sh` und `n8_admin.py` sind wieder in allen N8-Systemen gleich. Die Root-Helfer
  (Keep-Alive, Absturz-Wächter, Rechte) fassen den Datenordner nur noch mit den Rechten des Dienstes an und folgen keinem Symlink (aus
  N8 Gateway 0.10.1). Dazu: Keep-Alive fragt
  Ports nur beim Kernel ab, harmlose Journal-Zeilen werden im Absturzbericht nur gezählt, längere Zeit für „Berechtigungen korrigieren“,
  Demo-Absturzprotokolle.
- Doku: *Sicherheit* um „Datenbank-Pflege einmal pro Woche“ ergänzt; die Datenbank wird über die bestehende Verbindung gepflegt – auch verschlüsselt mit N8 DB-Crypt.
- Tests: `tests/test_n8_hardening.py` (DB-Pflege), `tests/test_n8_guard.py` (Anfragen ohne Längenangabe).

## [1.34.0] – 2026-12-02

### 🛡️ Verschlüsselte Kommunikation zwischen den N8-Systemen · 🔐 Datenbank verschlüsselt (N8 DB-Crypt, SQLCipher)

**🔐 Datenbank-Verschlüsselung (N8 DB-Crypt – derselbe Baustein wie im ADN-FRN-Server)**
- Die SQLite-Datenbank (Zugangsdaten für FRN, DMR und Zello, Zello-Private-Key, Sync-Schlüssel fürs Portal, Benutzer, Last Heard) lässt
  sich mit **SQLCipher verschlüsseln** (AES-256, HMAC-SHA512 je Seite, auch das WAL). Eine Kopie der Datei ist ohne den Schlüssel nicht lesbar.
- Der Schlüssel entsteht aus einem **Salz, das nur du kennst** (`scrypt`, N=2^15), und liegt als `data/.dbkey` (600) neben der Datenbank,
  damit der Dienst von selbst startet. **Das Salz wird nirgends gespeichert.** Gleiches Salz in allen N8-Systemen ist erlaubt – jedes
  leitet daraus seinen eigenen Schlüssel ab.
- **Neue Installationen sind standardmäßig verschlüsselt:** `install.sh` installiert SQLCipher (fertiges Paket, auf armhf gebaut) und
  fragt in Schritt 3 nach dem Salz – erzeugt (40 Zeichen, ohne 0/O und 1/I) oder eigene Phrase, zur Kontrolle abtippen.
  Ohne Terminal landet das Salz nur für root lesbar in `/root/n8crosslink-salz.txt`. `N8X_DB_ENCRYPT=0` schaltet es ab.
- **Bestehende Installationen:** Hinweisbalken für Admins (7 Tage ausblendbar) und **🧭 Assistent** unter Admin → 🖥️ System →
  **🛡️ Verschlüsselung** in 5 Schritten (Was passiert · Salz · Aufschreiben · Noch einmal tippen · Verschlüsseln), nur für Superadmins,
  mit Superadmin-Passwort bestätigt. Der Dienst startet neu und verschlüsselt **vor dem Öffnen** (Export, Prüfung jeder Tabelle, Tausch,
  Klartext überschrieben). Geht etwas schief, bleibt alles, wie es war. **🔁 Neues Salz** wechselt den Schlüssel (Rekey).
- **🔧 SQLCipher jetzt installieren** im Assistenten (= „Korrigieren“ unter Berechtigungen & sudo).
- Konsole: `install.sh --db-encrypt`, `install.sh --db-key-recover` (Schlüsseldatei aus dem Salz neu), `cli db-status|db-salt|db-encrypt|db-key-recover`,
  neu `cli get ABSCHNITT SCHLÜSSEL`. `--diagnose` zeigt den Zustand, `--check-perms` prüft `.dbkey` (600) und SQLCipher.
- **Backups** bleiben auf jedem Rechner einspielbar: die Datenbank liegt darin als normale SQLite-Datei (das Backup ist ja als Ganzes
  AES-256-GCM-verschlüsselt); beim Einspielen wird sie mit dem Schlüssel **dieses** Rechners verschlüsselt.
- Installer, Keep-Alive (`n8-admin.conf`) und Rechteprüfung lesen die Datenbank jetzt über das Programm statt mit `sqlite3` – das geht auch verschlüsselt.

| | Vorher | Nachher |
|---|---|---|
| Kopie von `crosslink.db` | FRN-/DMR-/Zello-Passwörter, Zello-Key und Sync-Schlüssel lesbar | ohne Schlüssel *„file is not a database“* |
| Neue Installation | unverschlüsselte Datenbank | verschlüsselt ab dem ersten Start (abschaltbar) |
| Backup einer verschlüsselten Datenbank | – | auf jedem Rechner einspielbar, dort neu verschlüsselt |

**🔗 Übersicht: Verbindungen und ihr Schutz**
- Unter 🛡️ Verschlüsselung steht jede Verbindung des Crosslinks mit Gegenstelle, Schutz und Zustand: Webinterface (HTTPS? Web-Port nur
  lokal?), Live-Daten fürs N8-Portal (HTTPS + Ende-zu-Ende mit dem Sync-Schlüssel), Impressum/Ticker vom Portal (HTTPS), FRN Master &
  Backup (HTTPS), Zello (wss), Updates und ID-Listen (HTTPS), dazu FRN, DMR/HBP und AMBEserver als 📜 „Protokoll ohne Verschlüsselung“.
  Offene Punkte stehen in Gelb mit dem Weg zur Abhilfe.

**📻 FRN Master & Backup nur noch über HTTPS**
- Die Erkennung von Master & Backup fragt das Dashboard des FRN-Servers jetzt **nur noch über HTTPS mit geprüftem Zertifikat**.
  Unverschlüsseltes `http://` gibt es nur noch für Server im eigenen Netz (private Adressen, localhost). Die Antwort entscheidet, wohin
  sich der Crosslink mit dem FRN-Konto anmeldet – unterwegs kann so niemand einen falschen „Master“ unterschieben. Gilt auch für die
  Raumliste aus dem Dashboard.

| | Vorher | Nachher |
|---|---|---|
| Master & Backup von `frn.example.org` | erst https, bei Fehler **http** | nur https (Zertifikat geprüft) |
| Master & Backup von `192.168.1.20` | https, dann http | https, dann http (eigenes Netz) |

**🌐 Installer: Webinterface nur noch über HTTPS**
- Hat der Installer die Domain mit Let's Encrypt eingerichtet, bietet er gleich an, den Web-Port nur noch lokal lauschen zu lassen –
  von außen geht es dann nur noch verschlüsselt über `https://`.

**🧩 Was die anderen N8-Systeme brauchen**
- Für Crosslink nichts: Portal-Feed (N8PF1) und N8 Legal waren schon Ende-zu-Ende bzw. über HTTPS verschlüsselt.
- `n8_dbcrypt.py` ist der Baustein aus dem ADN-FRN-Server, ergänzt um `RECOVER` (der Konsolenbefehl in den Meldungen je System) – das kann
  der ADN-FRN-Server übernehmen. In **HBlink4-FreeRadioID** fehlt N8 DB-Crypt noch.
- FRN und DMR/HBP selbst verschlüsseln geht nur mit einem Tunnel bis zum Server (z. B. WireGuard) – die Protokolle bleiben unverändert,
  damit jeder FRN- und DMR-Server weiter funktioniert.

**🧪 Tests & Doku**
- Neu `tests/test_dbcrypt.py` (7 Tests: bestehende und neue Datenbank verschlüsseln, ohne Schlüssel klare Meldung, kein Klartext in
  Datei und WAL, Backup/Wiederherstellung in alle Richtungen, `cli get`, Konsole und Wiederherstellung des Schlüssels, Assistent im
  Webinterface mit Rechten, Übersicht der Verbindungen, FRN Master & Backup nur über HTTPS). `tests/sim_e2e.py` weiter 56/56.
- Neue Seite [docs/VERSCHLUESSELUNG.md](docs/VERSCHLUESSELUNG.md) mit Screenshots; ergänzt: INSTALLATION, BACKUP, SICHERHEIT,
  KONFIGURATION, FEHLERSUCHE, README und die Anleitung in 9 Sprachen (Kapitel 10). Screenshots mit `tests/screenshots_crypto.py`.

## [1.33.0] – 2026-12-01

### 📰 News-Ticker des Portals · ⚖️ Impressum & Datenschutz vom Portal übernehmen · ⚡ Widget im Portal live per Push

**📰 News-Ticker unter der Kopfzeile (N8 Kit 1.7.0)**
- Unter der Kopfzeile läuft eine schmale Leiste über die ganze Breite mit den **neuesten Schlagzeilen des N8-Portals** – wie im Live-Dashboard
  des adn-frn-server. Angeheftete zuerst, wichtige in Orange, mit Symbol und Datum; ein Klick öffnet die News, „Alle News →“ die Übersicht.
- Läuft langsam, hält unter der Maus und mit Tastaturfokus an, steht bei „Bewegung reduzieren“ still. Auf dem Handy kompakt (nur Symbol + Titel).
- **Ohne Anfrage aus dem Browser beim Portal:** N8 Crosslink holt die Schlagzeilen selbst und reicht sie unter `GET /api/n8/ticker` weiter –
  höchstens alle 2 Minuten für alle Besucher zusammen, bedingt mit `If-None-Match` (ohne Änderung 304), bereinigt (nur bekannte Felder,
  nur http/https-Links, höchstens 15). Fällt das Portal aus, bleibt die letzte Liste bis zu einer Stunde stehen. Passt zur
  Content-Security-Policy (`connect-src 'self'`) und schickt keine Besucherdaten an Dritte.
- Die Leiste verschwindet, wenn das Portal den Ticker abschaltet oder keine News hat.
- Neuer gemeinsamer Baustein **N8 Ticker 1.0** (`n8crosslink/web/n8_ticker.py`, nur Standardbibliothek); `n8-kit.js` auf **N8 Kit 1.7.0**
  (`N8Kit.ticker`, Vorgabe für die Kopfzeile jetzt `.n8-topbar, .topbar`), Ticker-Stil in `n8-kit.css`.

**⚖️ Impressum & Datenschutz vom Portal übernehmen (N8 Legal 1.1)**
- **Standard: vom N8-Portal übernehmen** (`https://www.auf-der-nachtschicht.de`) – die Angaben werden nur noch am Portal gepflegt und
  sind in allen N8-Systemen gleich. Abschaltbar mit **✏️ Eigene Angaben** unter 🎨 Darstellung → ⚖️ Impressum & Datenschutz → 🔗 Quelle der Angaben.
- **Stündlicher Abgleich** (erster nach 1,5–5,5 Minuten) und **🔄 Jetzt abgleichen**: bedingter Abruf mit `ETag`/`If-None-Match` – hat
  sich am Portal nichts geändert, antwortet es mit **304, nichts wird übertragen**. Prüfsumme SHA-256, nur `https://`, höchstens 512 KB.
- Übernommene Angaben sind im Adminpanel nur zum Ansehen (🔒) mit Herkunft, Änderungs- und Prüfzeit; die Datenschutzerklärung entsteht
  weiter aus den Funktionen von N8 Crosslink.
- Wer eigene, bestätigte Angaben hat, die vom Portal abweichen, behält sie beim ersten Abgleich automatisch („Eigene Angaben“).
- Neu: `GET /api/legal/export` (mit ETag, 304) – jedes N8-System kann selbst Quelle sein; `POST /api/admin/legal/source`,
  `POST /api/admin/legal/sync`. Zustand als `n8.legal.sync` in der SQLite-Datenbank (meta).
- `n8_legal.py` und `n8-legal.js` auf **N8 Legal 1.1.0** (gleich wie im adn-frn-server 2.65.0).

**⚡ Widget im Portal live per Push**
- N8 Crosslink meldet sich **selbst beim Portal**, sobald sich etwas ändert – das Widget auf der Portal-Seite ist damit **ohne Verzögerung live**.
  Nur bei echter Änderung (Fingerabdruck ohne Zeit), höchstens 1× je Sekunde, sonst alle 5 Minuten ein Lebenszeichen; das Portal fragt
  dann nur noch alle 15 Minuten. Deutlich **weniger Verkehr** als das bisherige Abfragen alle 30 Sekunden.
- Ziel und Takt kommen verschlüsselt mit jeder Anfrage des Portals (`data.push`, geprüft: http/https-Adresse auf `/api/n8/feed/push`,
  Widget-Nummer, Takt 1–60 s / 30–3600 s). Der Push ist N8PF1-verschlüsselt mit dem Sync-Schlüssel; kein Push vor der ersten Anfrage
  und keiner mehr 30 Minuten nach der letzten. Bei Fehlern wartet N8 Crosslink länger (5 s bis 5 min), bei 403/404/410 bis zur nächsten Anfrage.
- Der kleine Push-Thread startet erst, wenn ein Portal fragt. Die Zahlen von heute kommen dafür höchstens alle 10 s aus der Datenbank.
- `n8crosslink/n8feed.py` gleich wie im adn-frn-server 2.66.0 (`Pusher`, `push_target_from`).

**🧪 Tests**
- `tests/test_n8_ticker.py` (seltener, bedingter, bereinigter Abruf, Ausfall, Adresswechsel), `tests/test_legal.py` (Übernahme vom
  Portal, 304 ohne Übertragung, nur ansehen, eigene Angaben, Export mit ETag, Ticker über den eigenen Server),
  `tests/test_portal_feed.py` (Push nur bei Änderung, Lebenszeichen, verschlüsselt, Widget-Nummer).
- Doku: [docs/KONFIGURATION.md](docs/KONFIGURATION.md) (Push, Ticker) und [docs/IMPRESSUM-DATENSCHUTZ.md](docs/IMPRESSUM-DATENSCHUTZ.md) mit neuen Screenshots (erfundene Demo-Daten).

## [1.32.0] – 2026-11-30

### ⚖️ Impressum und Datenschutzerklärung – auf jeder Seite, im Adminpanel pflegbar (N8 Legal, gleich in allen N8-Systemen)

**📄 Öffentliche Seiten**
- **`/impressum`** – Angaben nach § 5 DDG (Name, Anschrift, Kontakt), Verantwortlicher nach § 18 Abs. 2 MStV, Haftung für Inhalte und
  Links, Hinweis zur Verbraucherschlichtung.
- **`/datenschutz`** – Datenschutzerklärung mit Verantwortlichem, Server-Protokollen, Cookies (nur technisch notwendige: Sitzung,
  Sprache, Anzeige), Benutzerkonten, Funkbetrieb und Live-Anzeige, **Profilbilder von FreeRadioID.net** (vom Server geladen), **Zello** (Zello Inc., USA), Statistiken, Hosting/TLS und den Rechten nach Art. 15–21 und 77 DSGVO.
- Beide Seiten werden **auf dem Server erzeugt** – lesbar ohne Anmeldung und ohne JavaScript, im N8-Design.
- In der **Fußzeile** stehen jetzt **„Impressum · Datenschutz“**.

**⚙️ Adminpanel: 🎨 Darstellung → ⚖️ Impressum & Datenschutz**
- Betreiber & Anschrift (Name, Verein/Club/Firma, Straße, PLZ/Ort, Land, Rufzeichen), Kontakt & Verantwortung (E-Mail, Telefon,
  Verantwortlicher nach MStV, Register/USt-IdNr., Hosting-Anbieter), Zusatztext fürs Impressum.
- E-Mail wahlweise **verschleiert** (`info(at)…`, Vorgabe) oder als Mail-Link.
- Datenschutzerklärung als **Vorlage** (aus den Angaben und den Funktionen von N8 Crosslink erzeugt, mit Ergänzung) oder als **eigener
  Text**; „📋 Vorlage übernehmen“ kopiert die Vorlage zum Anpassen. Texte in Markdown light, sicher umgewandelt (kein HTML/Script).
- **💾 Speichern & bestätigen**, **⟲ Standard**, Vorschau-Knöpfe; jede Änderung steht im Admin-Protokoll (`legal_changed`).
- Gespeichert als ein Wert in der SQLite-Datenbank des Dashboards.

**🔔 Vorbelegung und Hinweisbalken**
- Vorbelegt mit **Dennis Prohl · info(at)auf-der-nachtschicht.de** (Die N8schicht). Wer N8 Crosslink selbst betreibt, trägt seine eigenen
  Angaben ein.
- Bis die Angaben **bestätigt** sind und Name, E-Mail und **Postanschrift** vorliegen, sehen Admins nach der Anmeldung einen
  **Hinweisbalken** („Jetzt prüfen“) und im Menü ein **!** – auch bestehende Installationen nach diesem Update.

**🧩 Technik**
- Neuer gemeinsamer Baustein **N8 Legal 1.0** (n8crosslink/web/n8_legal.py, n8crosslink/web/static/n8-legal.js) – dieselben Dateien in adn-frn-server, HBlink4-FreeRadioID, N8 Crosslink,
  N8-HotSpot und N8-Gateway.
- Neue Routen: `GET /impressum`, `GET /datenschutz`, `GET /api/legal`, `GET|POST /api/admin/legal`, `POST /api/admin/legal/reset`.
- Neuer Test `tests/test_legal.py`; neue Anleitung [docs/IMPRESSUM-DATENSCHUTZ.md](docs/IMPRESSUM-DATENSCHUTZ.md) mit
  Screenshots; `IMPRESSUM.md` im Repository.

## [1.31.0] – 2026-11-29

### 🔗 Die N8-Systeme über Kreuz im Link-Menü · ⚡ Update startet nur neu, wenn sich etwas geändert hat · 🌙 N8schicht-Logo-Set

**🔗 Link-Menü über Kreuz (wie Master & Backup)**
- Holt die Portal-Seite eines adn-frn-server (ab 2.39.0) die Live-Daten dieses Crosslinks, schickt sie die **Links des N8-Netzes** mit: das
  Portal selbst (bei Master & Backup beide) und alle anderen Systeme mit Widget (HBlink4 DMR, N8 Hotspot, N8 Gateway).
- Sie stehen **oben im Link-Menü**, jeweils mit dem **Logo des Systems** (Mini-Badge aus dem N8schicht-Logo-Set). Die eigenen Links folgen
  nach einer Trennlinie, doppelte Adressen nur einmal. `/api/info` liefert sie als `net_links`.
- Nur aus einer gültigen, mit dem Sync-Schlüssel verschlüsselten Anfrage; geprüft (bekannte Systeme, nur http/https, höchstens 8),
  gespeichert in `data/n8net.json`, nach 24 h ohne Abruf wieder weg. LAN-Adressen sehen nur Besucher aus dem LAN.
- `n8crosslink/n8feed.py` (in allen N8-Systemen gleich): `answer_request(…, on_data)`, `links_from()`, `NetLinks`.

**⚡ Update: Neustart nur, wenn sich etwas geändert hat (gleiche Regel in allen N8schicht-Projekten)**
- Der Installer (Update-Modus) vergleicht vor und nach dem Kopieren: Programm, `requirements.txt`, installierte Python-Pakete, Vocoder-
  Bibliothek, systemd-Unit samt Drop-ins und Vocoder-Einstellung. Unverändert und der Dienst läuft → **kein Neustart**, alle Netze bleiben
  verbunden. Sonst wie bisher Neustart mit Prüfung der Weboberfläche und Rückkehr zur vorigen Version, wenn sie nicht antwortet.
- `scripts/n8-admin.sh` (Keep-Alive) auf dem Stand des N8 Admin-Kits mit `restart-plan` und Neustart nur geänderter Dienste.

**🌙 N8schicht-Logo-Set**
- `n8crosslink/web/static/n8logos/`: für jedes N8schicht-System Icon (512×512), breites Logo (1200×360), Symbol und Mini-Badge als SVG –
  erzeugt mit `tools/n8logos/make.py` im adn-frn-server, gleich in allen Projekten.

**Doku & Tests**
- [`docs/KONFIGURATION.md`](docs/KONFIGURATION.md) (Link-Menü), [`docs/BETRIEB.md`](docs/BETRIEB.md) (Update), Bild `links-n8-netz.png`.
- Test `test_portal_feed.py::test_network_links_across`; `tests/demo_server.py` kann mit `N8X_DEMO_DIR` einen festen Datenordner nutzen.

## [1.30.0] – 2026-11-27

### ⚡ Pegel und Audio-Spektrum in Echtzeit, Spektrum über den ganzen Bereich 0–4 kHz

**Echtzeit statt geglättet**
- Bisher schickte die Bridge höchstens alle 40 ms einen Messwert – und weil FRN den Ton in **200-ms-Paketen** liefert, kam dort
  praktisch nur **ein Wert je 200 ms** an. Die Seite glättete dazwischen stark, dadurch wirkte alles träge.
- Jetzt wird **jeder 20-ms-Tonrahmen** einzeln gemessen (Pegel, Spitze, Spektrum) – **50 Werte je Sekunde**. Rahmen, die zusammen
  ankommen, gehen als eine Meldung hinaus, und die Seite **spielt sie im 20-ms-Takt ab**, so wie der Ton selbst läuft.
- Anzeige ohne Trägheit nach oben: jeder neue Wert wird **sofort** übernommen. Nach unten klingt sie nur kurz aus
  (Pegel 60 dB/s statt 26 dB/s, Spektrum-Balken volle Höhe in ~0,35 s). Spitzenmarken halten 0,35 s (Spektrum) bzw. 0,8 s (Pegel).
- Hängt die Anzeige mehr als ~250 ms hinterher (z. B. nach einem Netz-Stau), springt sie auf den neuesten Stand.
- Schneller als das Netz liefert, geht es nicht: Bei FRN liegt immer ein 200-ms-Paket dazwischen, bei DMR und Zello 60 ms.

**Spektrum über den ganzen möglichen Bereich**
- **0 Hz bis 4 kHz** statt 120 Hz bis 3,9 kHz, **48 Bänder** statt 32, auf der **Mel-Skala** (unten feiner, oben gröber – wie man
  hört). Achse: 0 · 250 · 500 · 1k · 2k · 3k · 4k. Feinere Auflösung: 32-ms-Fenster, FFT mit 512 Punkten.
- **Warum nicht bis 16 kHz?** Alle drei Netze kommen mit **8 kHz Abtastrate** in die Bridge (FRN GSM, DMR AMBE+2, Zello wird
  beim Dekodieren auf 8 kHz gebracht). Ein 8-kHz-Signal enthält nach Nyquist nur Frequenzen bis **4 kHz** – das ist der ganze
  mögliche Bereich. Eine Achse bis 16 kHz wäre zu drei Vierteln immer leer. Die Seite richtet die Achse nach dem Wert `fmax`, den
  der Server mitschickt.

**Technik, Tests, Doku**
- Meldung `meter` jetzt `{"src","ms":20,"fmax":4000,"f":[[Pegel, Spitze, "48 Zeichen"], …]}`, ein Zeichen je Band (0…63) –
  50 Rahmen/s brauchen so nur rund 3 KB/s je Browser. Beschreibung in [docs/TECHNIK.md](docs/TECHNIK.md).
- `tests/test_spectrum.py` prüft Bänder 0–4 kHz, Pegel, Spitze und die Bündelung je Paket. Alle Tests und die Simulation
  (56/56) laufen durch. Bildschirmfotos `docs/screenshots/dashboard-live-*.png` erneuert.

## [1.29.1] – 2026-11-27

### 🔑 Eigenes Passwort ändern – auch als Superadmin

- Bisher war die **eigene Zeile** in *👥 Benutzer* gesperrt („du“): Ein Superadmin konnte sein Passwort nur von einem zweiten
  Superadmin ändern lassen. Jetzt ändert **jeder sein eigenes Passwort selbst**.
- Neuer Punkt im Benutzermenü oben rechts: **🔑 Passwort ändern**. Er öffnet *Admin → Benutzer* mit dem Formular **🔑 Mein Konto**
  (eigene Zeile, gekennzeichnet mit **DU**). Auch der Knopf *Passwort ändern* im Hinweis zum Standard-Login führt direkt dorthin.
- **Mein Konto:** Anzeigename · **aktuelles Passwort** · neues Passwort (min. 8 Zeichen) · neues Passwort wiederholen.
  - Ohne oder mit falschem aktuellem Passwort wird abgelehnt (mit 1 s Bremse gegen Raten), ebenso bei abweichender Wiederholung
    oder wenn das neue Passwort dem alten gleicht.
  - Nach dem Wechsel werden **alle anderen Anmeldungen** dieses Kontos beendet; die aktuelle bleibt. Die Meldung sagt, wie viele.
  - Eintrag im 📜 Protokoll: „Benutzer … hat das eigene Passwort geändert“.
  - Rolle, Sperre und Löschen gibt es für das eigene Konto weiterhin nicht (auch nicht über die API).
- Gespeichert wird wie bisher nur ein **PBKDF2-SHA256-Hash** (200 000 Runden, eigenes Salz) in der SQLite-Datenbank.
- **Superadmin:** Nach dem Wechsel erscheint der Hinweis, dass neue Backups mit dem neuen Passwort verschlüsselt werden und ältere
  weiter mit dem alten zu öffnen sind (auch in [docs/BACKUP.md](docs/BACKUP.md)).
- Technik: `PATCH /api/admin/users/<eigener Name>` mit `current_password`, `password`, `password2`; neue Funktionen
  `Database.verify_user()` (prüft, ohne „letzte Anmeldung“ zu ändern) und `Database.end_other_sessions()`. Das N8 Kit
  (`n8-kit.js`, `n8-kit.css`) kennt dafür das Formular „Mein Konto“ (`openSelf`, `onSelfPassword`), übersetzt ins Englische.
- Neuer Test `tests/test_own_password.py`. Doku: [docs/SICHERHEIT.md](docs/SICHERHEIT.md) Abschnitt „🔑 Eigenes Passwort ändern“
  mit neuem Bildschirmfoto `admin-mein-konto.png`; Bildschirmfoto `benutzermenue.png` erneuert.

## [1.29.0] – 2026-11-27

### 📊 Flüssige Pegelanzeige und Audio-Spektrum im On-Air-Display

**Pegel läuft flüssig**
- Bisher kam der Pegel nur mit den Statusmeldungen (5× je Sekunde) und sprang von Wert zu Wert. Jetzt schickt die Bridge während
  einer Durchsage eine eigene, kleine Live-Meldung **25× je Sekunde**, und die Seite zeichnet mit der **Bildwiederholrate des
  Bildschirms** (60 Hz und mehr): schneller Anstieg (~40 ms), ruhiger Abfall (26 dB/s), die weiße Spitzenmarke hält 1,2 s und
  sinkt dann langsam. Pausen zwischen den Paketen (FRN liefert 200-ms-Blöcke, DMR 60 ms, Zello 60 ms) werden überbrückt, statt
  dass die Anzeige auf null fällt und wieder hochspringt.
- Gilt für die Pegelanzeige im On-Air-Display **und** für die segmentierte Anzeige in der Statusleiste oben.
- Es werden nur noch die Segmente geändert, die sich wirklich ändern – das spart Rechenzeit im Browser.

**Audio-Spektrum statt Pegelverlauf**
- Rechts neben dem On-Air-Display steht jetzt **AUDIO-SPEKTRUM** statt des Pegelverlaufs: **32 Bänder von 120 Hz bis 3,9 kHz**
  (logarithmisch, wie man Sprache hört), als LED-Kette mit Fugen, leicht glühend, in der **Farbe des sprechenden Netzes**
  (FRN blau · DMR grün · Zello orange), nach oben heller. Jedes Band hat eine **Spitzenmarke**, die kurz stehen bleibt.
- Frequenzachse unten (250 · 500 · 1k · 2k · 3k Hz), oben rechts das Netz der sprechenden Station. Unten weiter Spitze und Ø des
  Durchgangs sowie die Ø-Dauer je Durchgang.
- Nach dem Durchgang sinken die Balken weich ab; danach zeichnet die Seite nichts mehr, bis wieder jemand spricht.
- Berechnet wird das Spektrum auf dem Server (`SpectrumMeter` in `n8crosslink/audio/dsp.py`: FFT über 64 ms mit Hann-Fenster) –
  der Browser muss nicht mithören, das Spektrum sehen also **alle Besucher**, ohne dass Ton übertragen wird. Die Meldung enthält nur
  Zahlen (keine Adressen); kommt ein langsamer Client nicht hinterher, wird nur die Anzeige ausgelassen, nie der Status.
- Rückfall: kommen (z. B. direkt nach einem Update vor dem Neustart) keine Spektrum-Meldungen, läuft der Pegel weiter aus den
  Statusmeldungen.

**Technik, Tests, Doku**
- Neue WebSocket-Meldung `meter` – beschrieben in [docs/TECHNIK.md](docs/TECHNIK.md) („Live-Anzeige: Pegel und Audio-Spektrum“).
- Neuer Test `tests/test_spectrum.py` (Bänder, Pegel, Spitze). Alle bisherigen Tests und die Simulation `tests/sim_e2e.py` laufen durch.
- Der Demo-Server (`tests/demo_server.py`) spielt jetzt echte Sprache aus `tests/audio/` statt Sinustönen, damit Spektrum und
  Bildschirmfotos realistisch aussehen. Die Bildschirmfotos `docs/screenshots/dashboard-live-*.png` sind neu.
- Übersetzung: „AUDIO-SPEKTRUM“ → „AUDIO SPECTRUM“.

**Benutzer & Passwörter (zur Klarstellung, unverändert)**
- Jeder Benutzer steht in der SQLite-Datenbank und lässt sich unter **⚙️ Admin → 👥 Benutzer & Zugang → Bearbeiten** ändern –
  auch das **Passwort** („Neues Passwort (optional)“, mindestens 8 Zeichen). Gespeichert wird nie das Passwort selbst, sondern ein
  **PBKDF2-SHA256-Hash mit 200 000 Runden und eigenem Zufalls-Salz** je Benutzer. Superadmins kann nur ein Superadmin ändern.

## [1.28.0] – 2026-11-27

### 📰 Live-Daten für die Portal-Seite des ADN FRN Servers

- **Neu: Portal-Feed.** Die Portal-Seite eines adn-frn-server (ab 2.33.0) zeigt diesen Crosslink als **Widget am Rand**: Netze online
  (FRN/DMR/Zello, 🟡 wenn eines offline ist), wer gerade spricht und in welche Netze es geht, Durchgänge, Sprechzeit und Stationen heute
  und zuletzt gehört (gesperrte Durchgänge nicht).
- Einstellung unter **🏠 Allgemein**: *📰 Live-Daten für die Portal-Seite* (Standard aus) und *Sync-Schlüssel für das Portal* (kommt aus dem
  Portal: 📰 Portal → 🧩 Widgets → 🎲 Neuer Schlüssel). Der Schlüssel wird wie die Passwörter nie angezeigt; leer lassen = unverändert.
- Neuer Endpunkt `POST /api/n8/feed`: **verschlüsselt mit dem Sync-Schlüssel** (scrypt, SHAKE-256, HMAC-SHA-256), jede Anfrage nur einmal
  und höchstens 5 Minuten gültig, falsche Versuche werden gebremst. Inhalt geht durch denselben Filter wie die öffentliche Seite –
  **keine IP-Adressen, keine Ports, keine Konten**.
- Neue Datei `n8crosslink/n8feed.py` (in allen N8-Systemen gleich). Tests: `tests/test_portal_feed.py`.
- Doku: [docs/KONFIGURATION.md](docs/KONFIGURATION.md) Abschnitt „📰 Live-Daten für die Portal-Seite“ mit Bildschirmfoto.

## [1.27.1] – 2026-11-26

### 📘 Neue Schritt-für-Schritt-Anleitung in neun Sprachen, bereinigte Doku

**Neu: [`docs/anleitung/`](docs/anleitung/README.md) – bebilderte Anleitung in neun Sprachen**
- Eine Anleitung mit Bildern für die ersten Schritte mit N8 Crosslink, jeweils in **Deutsch, English, Français, Français (Belgique),
  Magyar, Svenska, Nederlands, Italiano und Español**. Die Texte sind mit den Fachbegriffen des Funkbetriebs übersetzt und
  verwenden genau die Menünamen, die die Oberfläche in der jeweiligen Sprache zeigt.
- Jede Sprache hat **eigene Bildschirmfotos**: die Oberfläche ist darauf in dieser Sprache zu sehen. Gelbe Rahmen mit Ziffern
  zeigen, wo man klickt: ① ist der Punkt im Menübaum links, ② der Bereich, um den es geht. Die Ziffern im Text gehören dazu.
- Schritte: Installieren · Superadmin anlegen · Sprache wählen · FRN verbinden · DMR verbinden · Routing festlegen · eigene Domain mit HTTPS · Aktualisieren · Sichern & Neu anfangen.
- Oben in jeder Anleitung wechselt eine Sprachleiste zwischen den neun Sprachen; unten steht der Link zur ausführlichen
  deutschen Beschreibung. Die Übersicht [`docs/anleitung/README.md`](docs/anleitung/README.md) listet alle Sprachen.
- Die Bilder sind WebP-Dateien (rund 50 KB pro Bild), damit das Repository klein bleibt.
- Verlinkt in der readme oben in der Doku-Leiste und unter „Schnellstart“.

**Übersetzungen vollständiger**
- Jede Sprachdatei (`n8-i18n-*.js`) enthält jetzt alle Texte aller vier N8-Systeme, nicht nur die des eigenen Systems.
  Damit sind auch Texte übersetzt, die mehrere Systeme gemeinsam nutzen und die bisher nur in einem System gefunden wurden
  (z. B. in Meldungen des Keep-Alive, der Updates oder der Dienste). Die Dateien werden weiter erst geladen, wenn die Sprache
  gewählt ist – Deutsch und Englisch laden nichts zusätzlich.

**Doku bereinigt**
- Alle Stellen, die noch den alten Knopf **🔐 Login** und das Abmelden mit **⏻** neben dem Namen beschrieben, zeigen jetzt das
  neue **Anmeldefenster** und das Benutzermenü **Avatar + Name ▾** (Rolle, Passwort, Adminbereich, Abmelden).
- Alle Links und Bilder der Doku geprüft: keine toten Verweise.

## [1.27.0] – 2026-11-26

### 🌐 Neun Sprachen, neue Kopfleiste und ein Anmeldefenster für alle N8-Systeme (N8 Kit 1.6.0)

**Sprachmenü mit neun Sprachen**
- Statt des Umschalters **DE | EN** gibt es das Sprachmenü **🌐 DE ▾** mit **Deutsch, English, Français, Français (Belgique), Magyar, Svenska,
  Nederlands, Italiano und Español** – in der Kopfleiste und unten im Anmeldefenster. Bedienbar auch mit der Tastatur (↓ ↑, Esc).
- Übersetzt sind über **2200 Texte** der vier N8-Systeme mit den Fachbegriffen des Funkbetriebs (Rufzeichen → *indicatif*, *hívójel*,
  *anropssignal*, *roepnaam*, *nominativo*, *indicativo*; Talkgroup, Time Slot und Color Code bleiben wie im DMR-Alltag), dazu Regeln für
  Zahlen und Zeitangaben („vor 5 Min.“ → „il y a 5 min“, „5 perce“ …). **Français (Belgique)** nutzt das Französische mit belgischen
  Abweichungen (z. B. „GSM“) und dem belgischen Datumsformat.
- **Beim ersten Besuch gilt die Sprache des Browsers**, wenn es eine der neun ist, sonst Deutsch. Die Wahl gilt sofort und per Cookie für alle
  N8-Oberflächen auf demselben Server; `?lang=fr` (bzw. `hu`, `sv`, `nl`, `it`, `es`, `fr-BE`) im Link wählt die Sprache direkt.
- **Datum, Uhrzeit und Zahlen** folgen der Sprache (bisher immer deutsches Format).
- Jede weitere Sprache liegt in einer eigenen Datei `static/n8-i18n-<sprache>.js` (rund 80 KB) und wird **nur geladen, wenn sie gewählt ist** –
  beim ersten Aufruf noch vor dem Anzeigen der Seite, damit nichts auf Deutsch aufblitzt.
- Mit einem Sprach-Scan aller Seiten wurden außerdem Texte gefunden, denen bisher die deutsche oder englische Übersetzung fehlte; sie sind ergänzt.

**Einheitliches Anmeldefenster**
- In allen N8-Systemen dasselbe Fenster: Logo und Titel, Benutzername und Passwort mit **👁** zum Anzeigen, Hinweis bei eingeschalteter
  **Feststelltaste**, Schalter **„Angemeldet bleiben“**, Sprachmenü und ein Hinweis, ob die Verbindung verschlüsselt ist (🔒 HTTPS / HTTP).
- Fehler und Sperren (Login-Sperre des N8 Guard) erscheinen direkt im Fenster, das Fenster wackelt kurz; während der Anmeldung dreht ein
  Ladekreis im Knopf. Esc oder ✕ schließt (außer, wenn das Dashboard privat ist und die Anmeldung verlangt).

**Benutzermenü ▾ in der Kopfleiste**
- Angemeldet zeigt die Kopfleiste **Avatar + Name ▾**. Das Menü darunter: Name, Rolle (Superadmin, Admin, …) und die passenden Einträge –
  Konto bzw. Passwort, Adminbereich und **⏻ Abmelden**. Vorher waren es zwei lose Knöpfe.

**Kopfleiste auf Handy und Tablet**
- Unter 900 px Breite ist die Kopfleiste überall gleich aufgebaut: oben Logo, Titel und rechts Sprache · Links · Anmeldung als kompakte
  Knöpfe, darunter die Reiter als wischbare Leiste. Bisher sah jedes System auf dem Handy anders aus.

**In N8 Crosslink**
- Das eigene Anmeldefenster (auch „🧭 Superadmin anlegen“ beim ersten Start, mit Passwort wiederholen) ist durch das gemeinsame ersetzt.
- Benutzermenü statt „👤 Name · ⎋“: ⚙️ Adminbereich und Abmelden.
- Über 60 Texte, denen die englische Übersetzung fehlte, sind ergänzt – u. a. die ganze **AGC & Pegel**-Seite, Ports, Domains & HTTPS,
  FRN-Fehlerprotokoll und Raumauswahl, das Live-Funkgerät („Warte auf die nächste Durchsage …“) – dazu Regeln für die Meldungen im
  Ereignisprotokoll (Watchdog, Verbindungsfehler, Master/Backup erkannt). Damit stimmen auch alle weiteren Sprachen.
- 🔗 Links zeigt auf dem Handy das Symbol statt eines leeren „▾“.
- Doku: [Sicherheit](docs/SICHERHEIT.md), [Konfiguration](docs/KONFIGURATION.md) – Sprachen, Anmeldefenster, neue Bilder.

## [1.26.0] – 2026-11-26

### 🔐 Sicherheits-Update
Prüfung aller N8-Portale auf Sicherheitslücken, Fehler, Flooding, Brute-Force und Hintertüren. Hintertüren wurden keine gefunden. Behoben bzw. verbessert:

- **N8 Guard gegen Flooding** – neuer, in allen N8-Systemen gleicher Wächter vor dem Dashboard (`n8_guard.py`, Version 1.0.0):
  Anfragen-Budget je IP-Adresse (API 1200/min, Seiten 600/min, Anmeldung 30/min, WebSocket 60 neue/min und höchstens 24 gleichzeitig),
  darüber `429 Too Many Requests` mit `Retry-After`; zu große Anfragen werden mit `413` abgewiesen, bevor sie gelesen werden (Grenze 64 MB).
  Statische Dateien und die Let's-Encrypt-Prüfung zählen nicht mit. Der Speicher für die Zähler ist begrenzt (höchstens 20 000 IPs),
  damit ein Angriff mit vielen Adressen den Server nicht vollschreibt.
- **Login-Sperre:** Bisher konnte man beliebig oft Passwörter probieren. Jetzt sperren 5 Fehlversuche für denselben Benutzernamen oder
  10 von derselben IP in 15 Minuten für 15 Minuten (Meldung in der Anmeldemaske).
- **Gefälschte IP-Adresse:** Das Dashboard glaubte dem Header `X-Forwarded-For` von jedem Absender – ein Angreifer hätte damit Sperren und
  Protokolle umgehen können. Jetzt zählt nur die echte Verbindung; den Header nimmt uvicorn nur vom eigenen Rechner (Reverse-Proxy) an.
- **CSRF-Schutz:** Jede schreibende Anfrage an `/api/` braucht jetzt den Header `X-N8`, den nur die eigene Oberfläche mitschickt;
  Sitzungs-Cookie mit `SameSite=Strict` und über HTTPS `Secure`.
- **Werks-Login:** Solange `n8schicht / n8schicht` gilt, sind alle Admin-Änderungen gesperrt – außer dem Ändern des Passworts. Ein frisch
  installierter Crosslink kann so nicht von jemandem umgestellt werden, der das Werks-Passwort kennt.
- **Sitzungen nur als Prüfsumme:** In der Datenbank steht statt des Sitzungsschlüssels nur noch dessen SHA-256-Wert; eine Kopie der
  Datenbank (z. B. aus einem Backup) enthält keine gültigen Anmeldungen mehr. Bestehende Sitzungen werden beim Start umgestellt und bleiben
  gültig; Sitzungsliste und „Sitzung beenden“ funktionieren wie bisher.
- Tests: neue Prüfungen für CSRF, Sperre, Werks-Login, Flooding und gespeicherte Sitzungen.
- Doku: [Sicherheit](docs/SICHERHEIT.md) ergänzt.

## [1.25.0] – 2026-11-26

### 🏠 FRN: Raum aus dem Auswahlmenü
- **Raum (Net)** ist jetzt ein **Auswahlmenü** mit den Räumen des FRN-Servers – mit Anzahl der Stationen je Raum, wenn bekannt.
- Ausgelesen wird automatisch beim Öffnen von *Admin → FRN* und nach jeder Änderung von Server oder Port; **🔄** daneben liest neu.
- Drei Quellen, die beste gewinnt:
  1. **aktuelle Verbindung** – die Raumliste, die der FRN-Server nach dem Login schickt;
  2. **ADN-FRN-Server-Dashboard** (`/api/live`) – ohne Anmeldung, mit Stationszahl, versteckte Räume bleiben verborgen;
  3. **kurze FRN-Anmeldung** mit dem eingetragenen Konto (Liste lesen, sofort abmelden) – aber **nie**, solange der Crosslink mit
     demselben Konto schon online ist: der System Manager erlaubt jedes Konto nur einmal, eine zweite Anmeldung würde die Bridge stören.
- Unter dem Menü steht, woher die Liste kommt bzw. warum keine kam (Server nicht erreichbar, Anmeldung abgelehnt …).
- Steht der eingetragene Raum nicht in der Liste, bleibt er erhalten und ist markiert; **✏️ Anderer Raum …** erlaubt jeden Namen
  (z. B. versteckte Räume).
- Neuer Admin-Endpunkt `GET /api/admin/frn/rooms?server=…&port=…` (nur Admins, Servername geprüft).
- Tests: `tests/test_frn_rooms.py` (Anmeldung mit Raumliste, falsches Passwort, Dashboard, laufende Verbindung, keine
  Doppelanmeldung); End-to-End-Simulation jetzt 56/56 (simulierter FRN-Server schickt eine Raumliste).
- Doku: [KONFIGURATION.md](docs/KONFIGURATION.md#-raum-aus-dem-auswahlmenü), Screenshot *Admin → FRN* neu.

## [1.24.0] – 2026-11-25

### 🎚️ Neu: Audio & AGC – schnelle, einstellbare Pegelregelung in der ganzen Bridge
- **Neuer Admin-Bereich „🎚️ Audio & AGC“** (Betrieb). Alles wirkt **sofort, ohne Neustart**.
- **AGC am Eingang** (je Netz FRN, DMR, Zello schaltbar): jede Quelle wird auf den Zielpegel (−20 dBFS RMS) geregelt, bevor sie
  verteilt wird – leise und laute Stationen kommen gleich laut an.
- **AGC am Ausgang** (je Netz schaltbar): noch einmal je Ziel auf den Ausgangs-Zielpegel (−18 dBFS RMS), passend für AMBE+2 und Opus.
- **Schnell:** Regelschritt 5 ms, Angriffszeit 10 ms, Rückstellzeit 300 ms – einstellbar, ebenso höchste Verstärkung (15 dB) und
  Absenkung (20 dB). Die Verstärkung wird innerhalb jedes Schritts gleitend übergeblendet, es knackst nicht.
- **Torschwelle** (−50 dBFS): in Pausen bleibt die Verstärkung stehen – Rauschen wird nicht hochgezogen, kein „Pumpen“.
- **Limiter** nach jeder AGC (Decke −1 dBFS, sofortiges Ansprechen, weiche Kennlinie): **nichts übersteuert**.
- Die AGC beginnt bei jedem Durchgang neu; Pegelanzeigen (TX-Pegel) zeigen den Pegel nach der AGC.
- Rechenaufwand ≈ 0,2 ms je 20-ms-Rahmen (nur numpy, keine neue Abhängigkeit).

### 📻 Mehr aus dem FRN-Ton – für Zello und AMBE
- FRN kommt als GSM 6.10 und klingt dumpf. Neu am FRN-Eingang: **Tiefen-Filter 120 Hz** (Rumpeln, Brummen, Wind weg),
  **Präsenz +3 dB bei 2,2 kHz** (Verständlichkeit) und **Höhen +2 dB ab 3 kHz** (Brillanz) – danach AGC und Limiter.
  Davon profitieren Zello (Opus) und DMR (AMBE+2) gleichermaßen. Alle drei Werte einstellbar, 0 = aus.

### 🎛️ N8schicht-Vocoder: Quelle vor dem Encoder in Mitten und Höhen angehoben
- Neue Stufe **„🎚️ Vor dem Encoder“** in den Klang-Einstellungen: **Mitten +2 dB (2,2 kHz)** und **Höhen +4 dB (ab 2,8 kHz)** im
  Profil *N8schicht* – Stimmen kommen im DMR deutlicher, Konsonanten klarer. Ein **Limiter bei −1 dBFS** dahinter verhindert Übersteuern.
- Wirkt für jeden Vocoder (N8schicht, USB-Stick, AMBEserver) und auch im **Probehören**. Profil *DroidStar* bleibt unverändert (0 dB).

### 🧪 Tests & Doku
- Neue Tests `tests/test_agc.py`: Zielpegel bei leiser/normaler/übersteuerter Quelle, Limiter-Decke, Torschwelle, Filter ohne
  Sprünge an Rahmengrenzen, Höhenanhebung ohne Übersteuern; End-to-End-Simulation (55/55) mit AGC.
- Doku: [KONFIGURATION.md](docs/KONFIGURATION.md#-audio--agc) (Kette, alle Werte), [VOCODER.md](docs/VOCODER.md) (neue Regler).

## [1.23.0] – 2026-11-25

### 📻 Der Crosslink als Funkgerät (Vorlage: N8 Hotspot)
- Die Live-Ansicht ist jetzt **ein Gerät über die ganze Breite** im Stil des N8 Hotspot: Gehäuse mit Kopfleiste (Modell, Zustand) und
  **LEDs RX · TX · FRN · DMR · ZELLO · VOC** – RX **Magenta**, TX **Rot**, Dienst ok **Grün** (offline Rot, aus gedimmt).
- **Zwei Displays nebeneinander:** *On Air* (Route, Uhr, Avatar, Name in Display-Schrift, Details, Laufzeit, Pegel-Segmentanzeige)
  und *Pegelverlauf* (letzte 30 s, Spitze/Ø, Ø-Länge je Durchgang).
- **Instrumente im Gerät:** Vocoder-Qualität (Ring) und Durchgänge je Stunde.
- **Kanäle im Gerät:** die Netz-Karten sitzen jetzt im Funkgerät, **kleiner** (Schrift, Abzeichen, Abstände), die **Logos größer
  (52 px) und ohne weißen Rand** – sie füllen ihr Feld.
- **Tageszahlen im Gerät** (Netze online, gerade aktiv in Magenta, Durchgänge, Sendezeit, Stationen, blockiert) statt der Karten oben.
- Doku-Screenshots neu.

## [1.22.0] – 2026-11-25

### 📻 Live-Ansicht neu: OnAir wie ein Funkgerät
- **OnAir-Balken als Funkgerät-Display:** großer Avatar, Name in Display-Schrift, Route als Abzeichen (Quelle → Ziele), Details
  (Raum/TG, Ort, Land, DMR-ID, Band), **RX/TX-Lampen** und Laufzeit als Digitalanzeige.
- **Vier Instrumente darunter:**
  - **Pegel:** 30-Segment-Anzeige −60 … 0 dBFS mit Spitzenwert, Spitze und Durchschnitt des Durchgangs;
  - **Pegelverlauf:** Live-Grafik der letzten 30 s in der Farbe des Netzes (nach dem Durchgang blass stehen gelassen), Ø-Länge je Durchgang;
  - **Vocoder:** Qualitätsring in % (grün/gelb/rot) – für den laufenden Durchgang, wenn DMR beteiligt ist, sonst gesamt –, Rahmen
    Enc/Dec, Fehler, Neustarts, spät/Timeouts;
  - **Heute:** Balkengrafik der Durchgänge je Stunde (aktuelle Stunde hervorgehoben), Sendezeit, Stationen, Durchgänge je Netz.
- **Netz-Karten kompakter und symmetrisch:** passen sich der Breite an (gleich breite Spalten), jede Karte mit **Logo der Plattform** – das
  Icon-Set des verbundenen Servers (FRN-Server, DMR-Server, zello.com), größer (46 px); Status als Punkt, eine Zeile Details, kleine
  Routen-Abzeichen. Neu als vierte Karte: **Vocoder** mit eigenem Logo, Qualität, Enc/Dec und Art.
- Neu `neticons.py` + `GET /api/neticon/{frn|dmr|zello}`: holt das größte Icon des Servers (`<link rel=icon|apple-touch-icon>`,
  sonst übliche Pfade), nur echte Bilder bis 512 kB, SVG ohne Skript, keine IP-Adressen; Zwischenspeicher im Datenordner, täglich erneuert.
  Logos bleiben beim Aktualisieren stehen (kein Flackern).
- Doku-Screenshots neu (Skript `tests/screenshots.py` an das Baum-Menü angepasst).

### 🔤 Schriftauswahl mit Vorschau – in allen N8-Systemen (N8 Theme 2.1)
- Unter *Darstellung → 🎨 Aussehen* neue **Schriftauswahl mit Vorschau** (Rufzeichen, TG, Frequenz, Umlaute, Ziffern in jeder Schrift):
  **IBM Plex Sans** (neuer Standard, technisch und sehr gut lesbar), Inter, Barlow, Exo 2, Rajdhani oder die Systemschrift. Ein Klick wirkt
  sofort, gespeichert wird mit dem Aussehen.
- Zahlen, Anzeigen und Code stehen jetzt überall in **JetBrains Mono** (`--n8-mono`, auch `--mono`).
- Alle Schriften **selbst gehostet** (`fonts/` neben `n8-theme.js`, Fontsource 5.3.0, Schnitte 400/600/700, Latin + Latin-Extended, SIL OFL 1.1,
  Lizenz je Ordner) – keine Anfrage an Google Fonts oder andere fremde Server; die Sicherheitsregeln (`font-src 'self'`) bleiben unverändert.
- Gemeinsame Dateien `n8-theme.js`/`n8-theme.css` (N8 Theme 2.1) und die Prüfung des Themes um `font` erweitert; Doku um „Schrift“ ergänzt.

## [1.21.1] – 2026-11-25

### 📋 FRN-Fehlerprotokoll: Erklärung für „unknown owner“
- Meldet der SystemManager zu einem FRN-Server „unknown owner“, steht jetzt die passende Erklärung dabei: Die Besitzer-E-Mail des
  Servers (`server_owner`) ist kein bekanntes FRN-Konto – Sache des Server-Betreibers (beim ADN-FRN-Server: Einstellungen → Operator).

## [1.21.0] – 2026-11-25

### 🔁 FRN Master & Backup erkennen – der Master hat immer Vorrang
- Neu **„Master & Backup erkennen, Master hat Vorrang“** (FRN-Einstellungen, Standard an): Der Crosslink fragt das Dashboard des
  FRN-Servers (ADN-FRN-Server ab 2.21, `/api/info` → `cluster`), welcher Server Master und welcher Backup ist. Der **Master ist immer
  Priorität 1** – auch wenn unter *Server* das Backup steht.
- **Ausfall → Backup** wie bisher. **Neu: zurück zum Master.** Auf dem Backup prüft der Crosslink jede Minute, ob der Master wieder
  bereit ist (FRN-Port erreichbar, Java-FRN-Server läuft ohne Fehler beim SystemManager, keine Wartung). Nach 3 erfolgreichen Prüfungen
  hintereinander wechselt er **zwischen zwei Durchgängen** zurück (wartet höchstens 2 Minuten auf eine Pause). Der geplante Wechsel
  erscheint nicht als Störung.
- Anzeige: FRN-Karte und Ereignisprotokoll nennen „Master“ bzw. „Backup“; `info()` liefert `cluster` (Master, Backup, verbunden mit,
  letzte Prüfung) – in der öffentlichen Ansicht ausgeblendet.
- Ohne ADN-Dashboard bleibt es bei *Server* vor *Backup-Server*; die Rückkehr prüft dann nur den FRN-Port.
- Neues Modul `frn_cluster.py`; Ablauftest `tests/test_frn_master_backup.py` mit zwei nachgebauten FRN-Servern (Ausfall → Backup →
  Master zurück). Doku KONFIGURATION.md und BETRIEB.md.

## [1.20.4] – 2026-11-25

### 🗑 Abstürze bereinigen – in allen N8-Systemen
- **Admin → System → 💥 Abstürze**: jeder aufgeklappte Befund hat **🗑 Diesen Befund löschen**, unten gibt es **🗑 Alle löschen**
  (bzw. **🗑 Angezeigte löschen**, wenn nach einem Dienst gefiltert ist) – jeweils mit Rückfrage. Gelöscht werden der Eintrag in
  `crashes.jsonl` und das Protokoll `crash/<id>.log`; bei „Alle“ auch Reste und der Gelesen-Stand. Die laufende
  Faulthandler-Datei bleibt. Neue Befunde danach zählen wieder als neu.
- Neue Adresse `POST /api/admin/crashes/delete` (`{"all": true}` oder `{"ids": [...]}`), Konsole `n8-admin.sh crashes-clear`.
- Gemeinsame Bausteine `n8_admin.py`, N8 Kit 1.4.2 (`n8-kit.js`) und `n8-admin.sh` – gleich in allen N8-Systemen; Test `tests/test_crash_delete.py`.

## [1.20.3] – 2026-11-25

### 🐛 Update-Fenster: „Nicht aktualisiert“ statt fälschlich „zurückgenommen“
- Brach ein Update ab, bevor es irgendetwas geändert hatte (z. B. „von Hand geänderte Dateien“), meldete das Update-Fenster trotzdem
  „Das Update wurde zurückgenommen“ und hakte „Dienst startet neu“ ab – irreführend. Jetzt liest es das Ergebnis des Updates
  (`/api/admin/update-log`) und zeigt **„Nicht aktualisiert – es läuft unverändert die bisherige Version“** mit dem Grund. Nur ein
  echter Rückbau heißt weiter „zurückgenommen“ (mit Grund). N8 Kit 1.4.1, gleich in allen N8-Systemen.

## [1.20.2] – 2026-11-25

### 🛠️ Update: fehlende Programmdateien werden wiederhergestellt statt das Update abzubrechen
- „Update jetzt“ (`scripts/n8-admin.sh update`) brach ab mit „Im Programmverzeichnis wurden Dateien von Hand geändert – nichts
  aktualisiert“, wenn im Programmordner nur Dateien **fehlten** (z. B. Doku, LICENSE, `.github` – etwa nach einer Installation, die
  nicht alles kopiert hat). Jetzt stellt das Update **fehlende** Dateien aus git wieder her (`git checkout -- <Datei>`, im Protokoll:
  „N fehlende Programmdatei(en) aus git wiederhergestellt“) und läuft weiter. Wirklich **geänderte** Dateien sind weiterhin ein
  Grund zum Abbruch – nichts von Hand Geändertes geht verloren.
- Gemeinsames N8 Admin-Kit (`scripts/n8-admin.sh`), gleich in allen N8-Systemen.

## [1.20.1] – 2026-11-25

### 👥 Benutzer & Zugang komplett wie in HBlink4
- Neu **📜 Protokoll** unter *Benutzer & Zugang*: Anmeldungen (auch fehlgeschlagene, mit IP) und jede Änderung an Benutzern,
  Sitzungen und Diensten – wie in allen N8-Systemen (👥 Benutzer · 🔑 Sitzungen · 📜 Protokoll). Adresse `GET /api/admin/audit`.
- Gemeinsame Ansicht verbessert (N8 Kit 1.4): zusätzliche Spalten und Knöpfe je System (z. B. Beiträge und ✍️ Profil im Portal),
  Vorgabe-Rolle beim Anlegen, „Ports speichern“ nur wenn etwas änderbar ist.

### 🛡️ Absturz-Wächter: geplante Selbst-Neustarts
- Beendet sich ein Dienst absichtlich selbst (Neustart-Knopf, HTTPS umschalten, Neustart nach Update), meldet er das vorher
  (`n8_crash.mark_planned`) – der Absturz-Wächter hält das nicht mehr als Absturz fest. Gilt in allen N8-Systemen.

## [1.20.0] – 2026-11-25

### 👥 Benutzer & Zugang wie in HBlink4-FreeRadioID – in allen N8-Systemen gleich
- **👥 Benutzer** im Stil von HBlink4: Tabelle mit Avatar-Kürzel, Anzeigename, Rolle (Superadmin/Admin), **Letzte Anmeldung**, gesperrte
  Konten ausgegraut; oben „＋ Benutzer anlegen“ in einer Zeile, je Benutzer **Bearbeiten** (Anzeigename, neues Passwort, Rolle, **gesperrt**,
  Löschen mit Rückfrage). Gesperrte Benutzer können sich nicht mehr anmelden, ihre Sitzungen enden sofort.
- **🔑 Sitzungen** (neu): alle aktuellen Anmeldungen mit Benutzer, IP-Adresse, Browser, zuletzt aktiv und Ablauf – „Abmelden“ beendet eine
  Sitzung sofort; die eigene ist markiert.
- Regeln: Superadmins verwaltet nur ein Superadmin; das eigene Konto lässt sich nicht löschen, sperren oder in der Rolle ändern; der letzte
  Superadmin bleibt.
- Datenbank: Benutzer bekommen Anzeigename, gesperrt, letzte Anmeldung; Sitzungen IP, Browser, angelegt, zuletzt aktiv (wird beim Start
  automatisch ergänzt). Gemeinsame Ansicht `N8Kit.access.view` (N8 Kit 1.4), gleiche Adressen wie HBlink4:
  `GET/POST /api/admin/users`, `PATCH/DELETE /api/admin/users/<name>`, `GET /api/admin/sessions`, `DELETE /api/admin/sessions/<id>`.

### 🌐 Rubrik „Netz, Ports & Domains“
- Die Gruppe im Admin-Menü heißt jetzt in allen N8-Systemen **🌐 Netz, Ports & Domains** – mit **🔌 Ports** und **🔒 Domains & HTTPS** nach dem
  Vorbild von N8 Crosslink.
- **Web-Adresse (Bind)** und **Web-Port** stehen nur noch dort (unter 🔌 Ports), nicht mehr zusätzlich unter *Allgemein*.

## [1.19.2] – 2026-11-25

### 🐛 Behoben: „Fehler -15“ beim Neustart des eigenen Dienstes (Admin → System → Dienste)
- **Ursache:** Startet man die Weboberfläche über *Dienste* neu (oder stoppt sie), beendet systemd **alle** Prozesse des Dienstes – auch das
  gerade laufende `sudo systemctl …`. Das meldete sich mit Rückgabewert −15 (SIGTERM) zurück, die Oberfläche zeigte „Fehler -15“, obwohl
  der Neustart geklappt hatte; im Ereignisprotokoll stand „restart … – Fehler -15“.
- **Jetzt:** Der eigene Dienst wird erkannt (`/proc/self/cgroup`), die Antwort geht zuerst raus, eine Sekunde später wird der Neustart
  ausgelöst. Die Ansicht zeigt „Die Weboberfläche startet neu – einen Moment …“ und lädt sich von selbst neu, sobald sie wieder antwortet.
  Gemeinsamer Baustein (`n8_admin.py`, `n8-kit.js`), gleich in allen N8-Systemen.

### 🖥️ Ganze Browser-Breite: überall genau wie N8 Crosslink
- **Gleicher Seitenrand** in allen N8-Systemen: 12 px links und rechts, Kopfzeile und Inhalt stehen auf den Pixel genau wie in N8 Crosslink
  (vorher je nach System 12–16 px; `n8-kit.css`).

## [1.19.1] – 2026-11-25

### 💥 Absturz-Erkennung jetzt in allen N8-Systemen (N8 Kit 1.3)
- Der Absturz-Wächter, die Ansicht **System → 💥 Abstürze** und das Hinweisfenster nach der Anmeldung gibt es jetzt gleich in
  HobbyRadioPortal, ADN-FRN-Server (auch für den Java-FRN-Server), HBlink4-FreeRadioID (DMR-Server und Dashboard), N8 Hotspot
  (MMDVMHost, DMRGateway, MQTT, Weboberfläche) und N8 Crosslink.
- Das Drop-in heißt jetzt `n8-crashwatch-<projekt>.conf` (hier `n8-crashwatch-n8crosslink.conf`), damit sich mehrere N8-Systeme auf
  einem Server einen Dienst wie nginx teilen können; die Dateien der Anwendung sind je Dienst getrennt (`crash/fault-<dienst>.log`,
  `crash/last-<dienst>.json`).
- **Selbstheilung:** fehlt der Absturz-Wächter (z. B. nach einem Update über eine ältere `n8-admin.sh`), richtet ihn der Keep-Alive
  innerhalb einer Minute selbst ein.
- Die Bridge setzt den Absturz-Melder robust auf: ist der Datenordner nicht beschreibbar, läuft sie trotzdem (Befunde dann im Journal).

## [1.19.0] – 2026-11-25

### 💥 Neu: Absturz-Erkennung – jeder Absturz wird mit Ursache und Protokoll festgehalten, gemeldet und der Dienst neu gestartet
Die Bridge stürzte im Betrieb häufig ab, ohne dass erkennbar war, **welcher Teil** (FRN, DMR, Zello, Vocoder, Datenbank …) schuld war.
Ab jetzt wird jedes unerwartete Ende festgehalten – auf derselben Grundlage in allen N8-Systemen (N8 Kit 1.3 / `scripts/n8-admin.sh`):

- **Absturz-Wächter (systemd, als root):** `n8crosslink.service` bekommt ein Drop-in `n8-crashwatch-n8crosslink.conf` mit `ExecStopPost=+… crash-hook`.
  Nach **jedem** Ende des Dienstes prüft er, ob es geplant war (Stoppen/Neustart von Hand, Update, Keep-Alive, Herunterfahren). Alles andere
  wird festgehalten: **Absturz durch ein Signal** (z. B. SIGSEGV in einer C-Bibliothek), **Fehlercode**, **systemd-Watchdog** (Prozess hing 60 s),
  **Speicher voll (OOM)**, **Zeitüberschreitung**, **unerwartetes Ende** – mit den letzten 200 Zeilen des Journals, Coredump-Kurzinfo und
  dem Python-Stack. systemd startet den Dienst dabei sofort neu; bleibt er ausgefallen (`failed`), startet ihn der Keep-Alive neu
  (`reset-failed`, höchstens 4× je Stunde).
- **Welcher Teil war es?** Die Bridge selbst trägt bei:
  - **faulthandler** → `data/crash/fault-n8crosslink.service.log`: der Python-Stack **aller Threads**, wenn der Prozess hart stirbt (auch beim Watchdog-SIGABRT).
  - **Hänger-Wächter:** steht die Event-Loop länger als 8 s, wird ihr Stack festgehalten und zugeordnet, z. B. **„Datenbank ← DMR“**
    (= DMR wartete auf die Datenbank). Beendet systemd den Dienst danach, nennt der Befund genau diese Stelle. Auch kürzere Hänger
    (ab 16 s) werden als ⏳ *Hänger* festgehalten.
  - **Teile, die abstürzen, ohne den Prozess mitzureißen:** Verbindungsschleife von FRN/DMR/Zello, Hintergrundaufgaben (ID-Listen, Avatare,
    Update-Prüfung, Aufräumen, Watchdog), Live-Daten, unbehandelte Ausnahmen in Tasks und Threads – jeweils mit Traceback und Neustart des Teils.
  - **Vocoder-Prozess:** stürzt der N8schicht-Vocoder (C-Code im eigenen Prozess) ab oder hängt er, steht das Signal (z. B. *Signal 11 SIGSEGV*)
    und seine letzte Ausgabe samt Python-Stack im Befund; er wird wie bisher sofort neu gestartet.
- **⚙️ Admin → 🖥️ System → 💥 Abstürze:** alle Befunde mit Zeit, Art (💥 Absturz · ⏱️ Watchdog · 🧠 Speicher voll · ⏳ Hänger · 🧩 Teil abgestürzt ·
  ⚙️ Hilfsprozess · 💓 Keep-Alive-Neustart …), betroffenem Teil, Ursache und dem **vollständigen Protokoll** zum Aufklappen; Zähler je Teil
  für die letzten 7 Tage (anklickbar als Filter) und welche Dienste der Absturz-Wächter überwacht.
- **Hinweisfenster nach der Anmeldung:** gibt es neue Befunde, erscheinen sie direkt nach dem Admin-Login (und beim Öffnen des Adminbereichs)
  als Fenster – mit „Gelesen“, „Später“ und „Alle Abstürze ansehen“. Ungelesene zeigt das Admin-Menü als roten Zähler.
- Konsole: `sudo /opt/n8crosslink/scripts/n8-admin.sh crashes` zeigt die letzten Befunde. Dateien: `data/crashes.jsonl`, `data/crash/<id>.log`.

### 🐛 Behoben: wahrscheinliche Absturzursachen
- **Event-Loop stand beim Einlesen der ID-Listen still → systemd-Watchdog beendete die Bridge.** Die DMR-ID-Liste (≈ 300 000 Einträge)
  wurde in einem Rutsch in die Datenbank geschrieben; die Datenbank blieb so lange gesperrt (auf einem Raspberry Pi über eine Minute).
  Jeder Zugriff der Bridge – Ereignis, Last Heard, Talkgroup-Name, Sprecher-Name bei DMR – wartete darauf, die Event-Loop stand, das
  Lebenszeichen für systemd blieb aus und nach 60 s wurde der Dienst hart beendet. Jetzt: Einlesen in Häppchen (5000 Zeilen) in eine
  Zwischentabelle, Austausch in einem Zug am Ende; Auswerten der Listen und das nächtliche Aufräumen laufen außerhalb der Event-Loop.
- **Lebenszeichen für systemd entkoppelt:** es kam bisher aus der Watchdog-Runde, die beim Neuaufbau einer Verbindung oder des Vocoders
  warten musste. Jetzt eigene schlanke Aufgabe; Neuaufbauten sind auf 45 s begrenzt.
- **Hintergrundaufgaben starben still:** ID-Listen, Avatare, Update-Prüfung, Aufräumen und der Watchdog selbst werden jetzt überwacht
  und nach einem Fehler neu gestartet; die Live-Daten (Publisher) ebenso.
- **DMR-Empfang:** ein nicht dekodierbarer Rahmen beendete die Empfangsaufgabe, der Durchgang blieb „aktiv“ und sperrte alle anderen Netze.
- Neu: `tests/test_crashwatch.py` (Hänger, Task-Ausnahmen, Vocoder-Absturz mit SIGSEGV, Liste/Gelesen im Webinterface).

> Auf bestehenden Servern genügt **„Update jetzt“** – das Update richtet den Absturz-Wächter ein (`install.sh --check-perms` prüft ihn).

## [1.18.3] – 2026-11-25

### 🖥️ Ganze Browser-Breite und dieselbe Menüleiste in allen N8-Systemen
- **Volle Breite:** Seiten, Fußzeile nutzen jetzt die **ganze Breite des Browserfensters** (vorher höchstens 1400–1600 Pixel);
  der Rand passt sich der Fensterbreite an (10–24 Pixel).
- **Einheitliche Menüleiste nach dem Vorbild des ADN-FRN-Servers:** gleiche Höhe (64 px), gleiche Glas-Kachel, Logo 46 px, Titel 19 px mit
  Farbverlauf, Untertitel 12 px, das Hauptmenü als Pille in der Mitte (gleiche Knöpfe, gleiche Hervorhebung der aktiven Seite), rechts Links,
  DE | EN und Anmelden/Benutzer in gleicher Größe, darunter die schmale Statusleiste. Das gilt in HobbyRadioPortal, ADN-FRN-Server,
  HBlink4-FreeRadioID, N8 Hotspot und N8 Crosslink gleich (N8 Kit 1.2 „N8 Frame“, gemeinsam in `n8-kit.css`). Auf dem Handy bleibt die
  jeweilige kompakte Kopfzeile.

## [1.18.2] – 2026-11-25

### 🧭 Baum-Menü: anfangs zugeklappt, überall gleich
- Alle Gruppen des Admin-Menüs sind jetzt **standardmäßig zugeklappt** – offen ist nur die Gruppe der gerade gewählten Seite.
  Eine Gruppe, die du aufklappst, bleibt offen, bis du den Browser-Tab schließt (vorher wurde der Zustand dauerhaft gespeichert).
- Das gilt in allen fünf N8-Systemen gleich: HobbyRadioPortal, ADN-FRN-Server, HBlink4-FreeRadioID, N8 Hotspot und N8 Crosslink
  nutzen denselben Baum aus dem N8 Kit, mit denselben Gruppen in derselben Reihenfolge.
- Status-Punkte im Menü (z. B. ● online) stehen schlank rechts statt als Plakette.

## [1.18.1] – 2026-11-25

### 🐛 Fix: Keep-Alive startete einen gesunden Dienst neu („Antwort ist kein JSON“)
- **Ursache:** Macht die Anwendung HTTPS selbst (Let's Encrypt im Dashboard), leitet Port 80 nur noch auf `https://<domain>/` weiter.
  Der Keep-Alive fragte `http://127.0.0.1/api/n8/health`, bekam die Weiterleitung statt der Antwort, meldete „Antwort ist kein JSON“ –
  und startete deswegen die Bridge alle paar Minuten neu (bis zur Grenze von 4× je Stunde). Die Prüfung der Weboberfläche hielt die
  Weiterleitung dagegen fälschlich für „gesund“.
- **Weiterleitungen werden jetzt verfolgt – aber immer zurück auf 127.0.0.1** (gleiches Schema, gleicher Port, gleicher Pfad). So wird
  stets die Anwendung auf diesem Rechner gefragt, nie die öffentliche Adresse (kein Hairpin-NAT, kein Zertifikatsproblem, und
  `/api/n8/health` bleibt „nur lokal“). Eine Weiterleitung ins Leere zählt nicht mehr als „Weboberfläche antwortet“.
- **„Zustand unbekannt“ führt nie mehr zu einem Neustart.** Startet ein Dienst neu, dann nur, wenn die Anwendung ihn ausdrücklich als
  gestört meldet (oder wenn er nicht läuft / sein Port nichts annimmt). Keine oder eine fremde Antwort von `/api/n8/health` wird mit
  ❔ angezeigt und einmal ins Protokoll geschrieben – ob die Weboberfläche selbst lebt, prüft weiterhin ihre eigene Prüfung.
- Gilt für alle fünf N8-Systeme (gemeinsames `scripts/n8-admin.sh`).

> Auf bestehenden Servern genügt „Update jetzt“; danach den Keep-Alive unter *System → 💓 Keep-Alive* wieder fortsetzen, falls er pausiert ist.

## [1.18.0] – 2026-11-25

### 🧭 Neu: Admin-Menü als Baum – in allen fünf N8-Systemen gleich
- Die Reiterleiste im Adminbereich ist einem **Baum-Menü links** gewichen, wie im HobbyRadioPortal. Alle N8-Systeme
  (HobbyRadioPortal, ADN-FRN-Server, HBlink4-FreeRadioID, N8 Hotspot, N8 Crosslink) nutzen jetzt **dieselben Gruppen in derselben
  Reihenfolge**: 📡 Betrieb · 👥 Benutzer & Zugang · 🎨 Darstellung · 🌐 Netz & Domains · 🖥️ System.
- Gruppen lassen sich auf- und zuklappen (der Zustand wird im Browser gemerkt); auf dem Handy wird das Menü zu einer
  aufklappbaren Leiste „☰ <aktueller Bereich>“.
- Crosslink: Allgemein, Routing, FRN, DMR, Zello, Vocoder und ID-Listen unter **Betrieb**; Ports und Domains unter
  **Netz & Domains**; „🛠️ Bridge & Ereignisse“ und Backup unter **System**.

### 🖥️ Neu: Derselbe Bereich „System“ überall
- **⬆️ Update · 🧩 Dienste · 🔐 Berechtigungen & sudo · 💓 Keep-Alive** sind gemeinsame Ansichten des N8 Kit 1.1.0 und sehen in
  allen N8-Systemen gleich aus – mit denselben Texten, Knöpfen und Adressen (`/api/admin/services`, `/api/admin/perms`,
  `/api/admin/perms/fix`, `/api/admin/keepalive`, `/api/admin/update-log`).
- **Update:** Stand, GitHub, „Jetzt prüfen“, „Update jetzt installieren“ und daneben das **Update-Protokoll** mit dem Ergebnis des
  letzten Updates (erfolgreich / zurückgenommen).
- **Dienste:** Zustand, Autostart-Schalter und Starten · Stoppen · Neu starten – nur, was die sudo-Regeln freigeben.
- **Berechtigungen & sudo:** zeigt zuerst nur, was nicht stimmt; die bestandenen Prüfungen klappen auf. **🛠️ Korrigieren**
  repariert und prüft erneut.
- **Keep-Alive:** Zustand je Dienst, Internet, Heartbeat, Einstellungen und Protokoll.

### 🔓 Update ohne Passwort
- „Update jetzt“ fragte bei Crosslink schon bisher nicht nach dem Passwort – das gilt jetzt in allen N8-Systemen.

### 📐 Symmetrische Blöcke
- Kacheln einer Reihe sind im Adminbereich jetzt **gleich hoch**, die Knöpfe stehen unten bündig; eine einzelne letzte Kachel
  nimmt die volle Breite ein.

### 🧰 Kleinigkeiten
- N8 Kit: Schriften im Menü und auf den Knöpfen werden jetzt richtig gesetzt (die `font`-Kurzform mit `inherit` war ungültig und
  wurde vom Browser verworfen).

### 💓 Neu: Keep-Alive – hohe Verfügbarkeit ohne Zutun
- **Dienste-Wächter:** Ein systemd-Timer (`n8crosslink-keepalive.timer`) prüft **jede Minute als root**, ob jeder Dienst wirklich arbeitet –
  nicht nur „läuft“, sondern die Weboberfläche antwortet und **jedes eingeschaltete Netz** wirklich verbunden ist (FRN angemeldet, DMR am Master, Zello im Kanal, Vocoder bereit). Bleibt ein Dienst 5 Minuten krank (oder steht er auf `failed`), wird er neu gestartet,
  **höchstens 4× je Stunde** – danach meldet der Keep-Alive „aufgegeben“ statt endlos neu zu starten.
- **Netz-Wiederverbindung:** Fällt das Internet aus (1.1.1.1, 9.9.9.9 und github.com auf Port 443 nicht erreichbar), startet der
  Keep-Alive **nicht** sinnlos neu. Ist das Netz nach mindestens 60 s wieder da, startet er die Netzdienste einmal neu, damit
  alle Verbindungen sofort wieder stehen (abschaltbar).
- **Externer Ping (Heartbeat):** Optional eine Adresse für Uptime Kuma („Push“) oder Healthchecks.io – jede Minute ein Ping,
  wenn alles gesund ist, sonst die Fehler-Adresse. So merkst du auch, wenn der ganze Server weg ist.
- **Von Hand gestoppt bleibt gestoppt:** Wer einen Dienst im Webinterface stoppt, wird vom Keep-Alive nicht übergangen; erst
  „Starten“ gibt ihn wieder frei. Für Wartungen gibt es **⏸ 1 h pausieren**.
- Neue lokale Adresse `/api/n8/health` (nur von 127.0.0.1, nie über einen Proxy) liefert dem Keep-Alive den echten Zustand.
- Eingerichtet von `install`, `update` und `fix-perms`; `check-perms` prüft den Timer mit.

> Auf bestehenden Servern genügt „Update jetzt“ im Webinterface; der Keep-Alive richtet sich dabei selbst ein.

## [1.17.0] – 2026-11-25

**🧹 HobbyRadioPortal-Anbindung entfernt · 🧩 Dienste schlank: aktivieren, deaktivieren, starten, stoppen, neu starten.**

### 🧹 HobbyRadioPortal komplett entfernt
N8 Crosslink ist wieder eigenständig; das HobbyRadioPortal verwaltet die Brücke nicht mehr.
- Lokale Portal-Schnittstelle weg: `X-HobbyRadioPortal`/`X-Portal-User`, `N8X_PORTAL_LOCAL`, Benutzer `api:HobbyRadioPortal`, die
  Portal-Freigaben einzelner Admin-Adressen. Alle Admin-Adressen brauchen jetzt immer eine Anmeldung im Dashboard.
- Einstellungs-Beschreibung `GET/PUT /api/admin/settings` und `settings_schema.py` entfernt (gab es nur für das Portal).
- Installer ohne Rückfragen für den Web-Installer des Portals entfernt: `N8X_RESTORE`, `N8X_RESTORE_PASSWORD_FILE`, `N8X_WEB_PORT`,
  `N8X_LOCAL_LINKS`, `N8X_PORTAL_TOKEN_FILE`, `N8X_SETUP_FILE` und `cli apply-setup`. Wiederherstellen aus einem Backup geht weiter im
  Installer (mit Rückfrage), im Webinterface und per CLI.
- Adminportal: Hinweis „🔌 HobbyRadioPortal“ unter Benutzer, „📦 Umzug ins HobbyRadioPortal“ unter Backup und der Portal-Hinweis bei
  Domains & HTTPS entfernt; `n8x-certs.sh status` meldet kein `portal` mehr.
- Doku bereinigt (KONFIGURATION, SICHERHEIT, BACKUP, INSTALLATION, README); Tests `test_portal_local.py` und `test_apply_setup.py` entfernt.

### 🧩 Dienste (⚙️ Admin → 🛠️ System)
- Schlanke Liste: Status-Punkt und -Abzeichen (läuft / gestoppt / Fehler), **Autostart** als Schalter, je nach Zustand **🔄 Neu starten** und
  **⏹ Stoppen** oder **▶ Starten**. Stoppen und Autostart aus fragen nach (beim eigenen Dienst mit Hinweis auf den Konsolenbefehl).
- Neu freigegeben: `n8crosslink.service` und `n8crosslink-update.path` mit Starten, Stoppen, Neustarten, Autostart an/aus (vorher nur
  Neustart); alte Dienste wie bisher. Der Update-Dienst selbst wird nicht mehr gelistet (läuft über *Updates*).
- Die neuen sudo-Freigaben kommen mit dem Update; der Berechtigungsprüfer erkennt veraltete Freigaben und schreibt sie neu.
- Doku: BETRIEB.md (Abschnitt *Dienste*), Screenshot `admin-dienste.png`. Die Demo spielt systemd-Zustände vor.

## [1.16.0] – 2026-11-25

**🙈 Ohne Anmeldung sind keine IP-Adressen und Ports mehr sichtbar.**

### 🔒 Öffentliche Ansicht
- Besucher ohne Anmeldung bekommen alle Live-Daten bereinigt – `/api/state`, `/api/events`, `/api/lastheard`, `/api/info`, die Startseite und
  die Live-Verbindung `/ws`:
  - Adressfelder fallen weg (`server` von FRN/DMR/Zello, `host`, `ambeserver_host`, `usb_device`, `web_host`/`web_port` …) – Netzkarten und
    der Reiter *Netze* zeigen dann keine Server-Zeile.
  - Texte werden bereinigt: IPv4/IPv6 → `•••`, `host:port` → `host`, `Port 8080 und 443` → `Port •••`, `web_port=8070` → `web_port=•••`,
    `ws://127.0.0.1:8799/ws` → `ws://•••`. Hostnamen ohne Port, Versionsnummern, Uhrzeiten, Frequenzen, Talkgroups und normale Links bleiben.
    Das betrifft z. B. „DMR verbunden mit 192.168.79.204 …“ und „FRN: Verbindung zu …:10024 fehlgeschlagen“ im öffentlichen Ereignisprotokoll.
  - Auch der Servername in der Kopfzeile, falls dort eine IP oder ein Port steht.
- Angemeldete Admins sehen alles wie bisher; nach An- oder Abmelden baut die Seite die Live-Verbindung neu auf, damit sofort die passende
  Ansicht kommt. Das HobbyRadioPortal auf demselben Rechner bekommt weiter die vollständigen Daten.
- Neues Modul `n8crosslink/web/public.py`; Tests `tests/test_public_view.py` (Regeln, anonym ohne Adressen auch über `/ws`, angemeldet alles,
  Servername). Doku: SICHERHEIT.md.

## [1.15.0] – 2026-11-25

**📋 Öffentliches FRN-Fehlerprotokoll eingebunden – der Grund für abgelehnte FRN-Anmeldungen steht jetzt direkt im Adminportal.**

### 📋 FRN-Fehlerprotokoll (freeradionetwork.de)
- Der FRN-Server nennt bei einer Ablehnung meist keinen Grund; der FRN System Manager schreibt ihn aber in das öffentliche Fehlerprotokoll
  (<http://log.freeradionetwork.de:60080/error_log.php>, auf freeradionetwork.de unter *Hilfe → Fehlerprotokoll*). N8 Crosslink nutzt es jetzt
  überall, wo FRN im Spiel ist:
  - **Admin → 📻 FRN → 📋 FRN-Fehlerprotokoll:** Einträge zu eigenem Rufzeichen (Client) und den eigenen FRN-Servern (Server, Backup-Server),
    gleiche Meldungen zusammengefasst („7× seit 09:47“), mit deutscher Erklärung und Abhilfe; Abzeichen „nichts zu dir“ / „8 Einträge zu dir“ /
    „nicht erreichbar“; **🔄 Neu laden** und **📋 Komplettes Fehlerprotokoll öffnen**.
  - **Automatisch nach jedem FRN-Problem** (Login `WRONG`/`BLOCK`, Trennung, Verbindungsfehler): ein paar Sekunden später Blick ins Protokoll
    (höchstens alle 2 Minuten) und der Grund als Eintrag im **Ereignisprotokoll** – jede Meldung nur einmal. Die Meldung „FRN-Login abgelehnt“
    verweist darauf.
  - **`install.sh --diagnose`** gibt die passenden Einträge mit aus.
- Bekannte Meldungen mit Abhilfe: *wrong FRN password* (Passwort anfordern, genau das zugeteilte eintragen), *multiple connections …*
  (zweite Instanz mit denselben Zugangsdaten), *not listening on specified port* (Firewall/Portweiterleitung); weitere (gesperrt, unbekannt,
  Version, E-Mail) per Stichwort; Unbekanntes erscheint unverändert mit dem englischen Hinweis.
- Neues Modul `n8crosslink/frn_errorlog.py` (Abruf als JSON `?action=getLog`, 60 s Zwischenspeicher, Auswertung, Zuordnung, Zusammenfassung).
  API: `GET /api/admin/frn/errorlog[?force=1]` – Admins und das HobbyRadioPortal auf demselben Rechner.
- Tests: `tests/test_frn_errorlog.py` (Format, Zuordnung, Zusammenfassen, API, nicht erreichbar, automatische Meldung nur einmal).
  Die Demo zeigt ein Beispielprotokoll.

## [1.14.1] – 2026-11-25

**🐛 Domains & HTTPS und Berechtigungskorrektur scheiterten aus dem Webinterface mit „Read-only file system“.**

### 🐛 Behoben
- Der Dienst läuft mit `ProtectSystem=full`: `/etc` und `/usr` sind für ihn schreibgeschützt – und das erbt auch alles, was er per sudo
  startet, selbst als root. Dadurch konnte
  - **Domains & HTTPS** die nginx-Seite nicht schreiben (`n8x-certs.sh: line 100/121: /etc/nginx/sites-available/…: Read-only file system`)
    und **„Benötigte Pakete installieren“** nichts nach `/usr` installieren,
  - **Berechtigungen prüfen & korrigieren** die systemd-Units in `/etc/systemd/system` nicht korrigieren (`chown: … Read-only file system`) –
    und meldete trotzdem „alles in Ordnung“.
- Lösung: `n8x-certs.sh` und `install.sh --fix-perms/--check-perms/--build-vocoder` erkennen die Sandbox (`/etc` nicht beschreibbar) und starten
  sich als eigener kurzlebiger systemd-Dienst außerhalb der Sandbox neu (`systemd-run --quiet --wait --pipe --collect`). Ausgabe und
  Rückgabewert kommen wie bisher ans Webinterface. Die sudo-Freigaben bleiben unverändert eng, der Schutz des Dienstes bleibt an.
- Der Berechtigungsprüfer meldet zusätzlich, ob `systemd-run` vorhanden ist und ob die Prüfung wirklich außerhalb der Sandbox lief
  (`/etc` beschreibbar) – ein falsches „alles in Ordnung“ gibt es so nicht mehr.

### ⬆️ Aktualisieren
- Einfach **Admin → ⬆️ Updates → Jetzt aktualisieren**: Das Update läuft über `n8crosslink-update.service` (ohne Sandbox). Danach
  **🔒 Domains & HTTPS → Domain anlegen** erneut ausführen und unter **🛠️ System → 🔐 Berechtigungen & sudo** einmal **🛠️ Korrigieren**.

## [1.14.0] – 2026-11-25

**🔐 Berechtigungsprüfer mit Korrektur – und sudo wird mitgeprüft und eingerichtet.**

### 🔐 Berechtigungen & sudo prüfen und korrigieren
- Neuer Prüfer im Installer: **`install.sh --check-perms`** prüft, ohne etwas zu ändern, und meldet jede Regel einzeln (✔/⚠/✖, Rückgabe 1 bei
  Fehlern); **`install.sh --fix-perms`** prüft, korrigiert gezielt und prüft danach erneut („alle 3 Fehler korrigiert – erneut geprüft, alles in
  Ordnung“ oder was übrig bleibt). Mit `--check-perms --json` als Liste für das Webinterface.
- Geprüft werden (Details in BETRIEB.md): Dienstbenutzer (vorhanden, Gruppe `dialout`, keine Login-Shell), Programmdateien (`root:root`, nicht
  beschreibbar, Ordner 755, Skripte 755, venv, keine lesbaren Schlüsseldateien, kein `.cache`), Daten (`n8crosslink`, 750, Datenbank 640,
  `update.log` 644), systemd-Units (vorhanden, `root:root` 644, Dienst nicht als root, „Update jetzt“ aktiv), Quellordner (root), USB-Vocoder
  (Gerätegruppe), Domains & HTTPS (Prüfordner, nginx-Seiten).
- **sudo wird mitgeprüft und eingerichtet:** sudo installiert, `/etc/sudoers` bindet `/etc/sudoers.d` ein (fehlt es, wird `@includedir` ergänzt –
  vorher mit `visudo` geprüft), `/etc/sudoers.d/n8crosslink` `root:root` 440, gültig, **aktuell** (Vergleich mit den Freigaben, die der Installer
  jetzt schreiben würde) und **wirksam** (`sudo -l -U n8crosslink`), `system.json` vollständig. Bei einem Fehler werden Freigaben und
  `system.json` neu geschrieben; fehlt sudo, wird es installiert.
- Fehlende systemd-Units spielt die Korrektur aus `/opt/n8crosslink/systemd/` wieder ein (der Installer legt die Vorlagen dort jetzt ab) und
  aktiviert `n8crosslink-update.path`.
- Installer und Update prüfen am Ende automatisch noch einmal und korrigieren, was übrig ist.

### 🛠️ Webinterface: Admin → System → 🔐 Berechtigungen & sudo
- Neue Liste aller Prüfungen nach Bereichen, oben ein Abzeichen („alles in Ordnung“ / „2 Fehler“). Wird beim Öffnen geprüft;
  **🔍 Erneut prüfen** und **🛠️ Korrigieren** (zeigt die Ausgabe und das Ergebnis der zweiten Prüfung). Ersetzt den alten Knopf
  „Berechtigungen prüfen & korrigieren“.
- Ist sudo nicht eingerichtet oder verweigert, steht der Konsolenbefehl `sudo /opt/n8crosslink/install.sh --fix-perms` da.
- Neue sudo-Freigabe genau für `install.sh --check-perms --json` (andere Argumente verweigert sudo). API: `GET /api/admin/system/perms`;
  `POST /api/admin/system/fix-perms` liefert jetzt zusätzlich das Prüfergebnis. Nur Admins, Ereignisprotokoll.

### 🧰 Intern
- `setup_sudo` aufgeteilt in `sudo_rules` (Freigaben erzeugen) und `system_json`, damit Einrichten und Prüfen dieselben Regeln nutzen.
- Doku: Freigaben-Beschreibung in BETRIEB.md korrigiert (`n8x-certs.sh *` ist der einzige Platzhalter).
- Tests: `tests/test_perms.py` (API, nicht freigegeben, sudo verweigert, Freigaben decken jeden sudo-Aufruf ab, `--check-perms --json` als root).

## [1.13.0] – 2026-11-25

**🔌 Alle Ports einstellbar – an einer Stelle, wie beim DMR-Server.**

### 🔌 Neue Seite ⚙️ Admin → Ports
- Ein Bereich für alle Ports von N8 Crosslink, aufgebaut wie *HTTPS & web* bei HBlink4-FreeRadioID:
  - **🌐 Webinterface:** Web-Adresse (Bind, `0.0.0.0` / `::` / `127.0.0.1`) und Web-Port.
  - **🔒 nginx:** **HTTP-Port** und **HTTPS-Port** der Domains (Standard 80/443). Bei einem HTTPS-Port ≠ 443 leitet http:// auf
    `https://domain:Port` um.
  - **📻 FRN:** Server-, Backup- und System-Manager-Port. **📡 DMR:** Server-Port und neu der **eigene UDP-Port** der Brücke
    (`dmr.local_port`, 0 = beliebig wie bisher; fest z. B. für Firewall-Regeln oder NAT). **🎛️ Vocoder:** AMBEserver-Port.
    **💬 Zello:** Port aus der WebSocket-Adresse (Anzeige).
  - Je Zeile **⬇ eingehend / ⬆ ausgehend** und **TCP/UDP** – direkt als Liste für die Firewall.
- **💾 Ports speichern** prüft alles vorher (1–65535, Web-/HTTP-/HTTPS-Port verschieden, Web-Adresse als IP), speichert in einem Rutsch,
  schreibt vorhandene Domains sofort auf die neuen nginx-Ports um und sagt danach, ob die Brücke oder der Dienst neu starten muss
  (mit Knopf **♻️ Dienst neu starten**, solange Web-Adresse/-Port noch nicht aktiv sind). Jede Änderung im Ereignisprotokoll.
- API: `GET/POST /api/admin/ports`, `POST /api/admin/ports/apply` – nur angemeldete Admins, nicht das HobbyRadioPortal.

### 🔒 Domains & HTTPS
- Domains nutzen die eingestellten Ports; die Liste zeigt je Domain `Ports 80/443 → 127.0.0.1:8080` und warnt, wenn eine Domain noch andere
  Ports nutzt (**🔁 Ports auf alle Domains anwenden**). Link zu *🔌 Ports* direkt auf der Seite.
- Zertifikate holt certbot jetzt über eine **Prüfdatei (webroot, `/var/www/n8crosslink-acme`)** statt über das nginx-Plugin – N8 Crosslink
  schreibt die nginx-Seite selbst (HTTP-Block mit ACME-Pfad und Umleitung, HTTPS-Block mit TLS 1.2/1.3, HTTP/2, HSTS, WebSocket) und
  certbot fasst sie nicht mehr an. Dadurch funktionieren eigene Ports, und `python3-certbot-nginx` wird nicht mehr gebraucht.
- Hinweis auf der Seite: Let's Encrypt prüft immer über Port 80 – ein anderer HTTP-Port braucht eine Weiterleitung im Router.
- Belegungs- und Konflikt-Hinweise beziehen sich auf den eingestellten HTTP-/HTTPS-Port.

### 🛠️ root-Helfer `n8x-certs.sh`
- Neue Aufrufe: `status PORT HTTP HTTPS`, `add DOMAIN EMAIL PORT HTTP HTTPS [staging]`, **`ports PORT HTTP HTTPS`** (alle Domains umschreiben).
  Alle Ports werden geprüft (Zahl 1–65535, Web-, HTTP- und HTTPS-Port verschieden).
- Löschen nur noch über geprüfte Namen (`n8crosslink` bzw. `n8crosslink-<domain>`) und feste Pfade unter `/etc/nginx`.
- Die nginx-Seite des alten Installers wird beim nächsten Schreiben ins neue Format übernommen (alte Datei bleibt als `.bak`).
- Status liefert je Domain die Ports (`listen`, `ports_ok`) sowie `http_port`/`https_port`.

### 🧰 Installer
- Die HTTPS-Frage im Installer ruft den Helfer mit den Standard-Ports 80/443 auf; Berechtigungen des Helfers prüft `fix_perms` wie bisher.

### ✅ Tests
- `tests/test_domains.py`: Ports-API (Konflikte, ungültige Werte, Neustart-Hinweise, nginx-Umstellung), eigener DMR-UDP-Port, Eingabeprüfung
  des Helfers für `add`/`ports`/`status` mit Ports. Helfer zusätzlich gegen nginx/certbot-Stubs geprüft (Anlegen mit 8081/8443, Umstellen
  auf 80/443, Übernahme der alten Installer-Seite, Entfernen).

## [1.12.0] – 2026-11-25

**🔒 Domains & HTTPS mit Let's Encrypt im Adminportal – und neue LED-Farben: Rot = Senden, Magenta = Empfangen, Grün = Dienst ok.**

### 🔒 Domains & HTTPS (Let's Encrypt)
- Neuer Bereich **⚙️ Admin → 🔒 Domains & HTTPS**: eigene Domains für das Webinterface mit kostenlosem Zertifikat, ohne Konsole.
  - **📦 Benötigte Pakete installieren**: `nginx`, `certbot`, `python3-certbot-nginx`, automatische Erneuerung (certbot-Timer) an,
    nginx-Standardseite aus.
  - **Domain anlegen & Zertifikat holen**: nginx-Weiterleitung `Domain → 127.0.0.1:<Web-Port>` (mit WebSocket, `X-Forwarded-For`,
    `X-Forwarded-Proto`), dann certbot mit Umleitung http → https. Optional **Test-Zertifikat** (Let's-Encrypt-Staging).
  - Liste je Domain: wohin der DNS-Eintrag zeigt, HTTPS an/aus, Aussteller, Ablaufdatum und Resttage (rot unter 14 Tagen),
    **🔄 Erneuern**, **🔒 Zertifikat holen** (neuer Versuch), **Entfernen** (Weiterleitung und Zertifikat).
  - **🛡️ Nur noch über HTTPS**: Web-Adresse auf `127.0.0.1` – `http://IP:Port` ist dann von außen zu (Dienst startet neu).
  - Hinweise, wenn N8 Crosslink selbst auf Port 80/443 lauscht, Port 80 von einem anderen Programm belegt ist oder ein HobbyRadioPortal
    auf dem Rechner die Domains übernimmt. Die nginx-Seite des alten Installers wird erkannt.
- Neuer **root-Helfer `n8x-certs.sh`** (`status`, `deps`, `add`, `renew`, `remove`): eine sudo-Zeile, prüft Domain, E-Mail und Port selbst,
  schreibt nur `/etc/nginx/sites-available/n8crosslink-<domain>`, übernimmt nichts ohne `nginx -t` (sonst alter Stand zurück). Installer
  (Frage „HTTPS einrichten“) und Webinterface nutzen denselben Helfer; `fix_perms` setzt ihn auf root:root 755; `uninstall.sh` entfernt alle
  `n8crosslink*`-Seiten und fragt nach den Zertifikaten.
- Nur angemeldete Admins, nie das HobbyRadioPortal; jede Aktion steht im Ereignisprotokoll. API: `GET/POST /api/admin/domains`,
  `POST /api/admin/domains/deps`, `POST /api/admin/domains/{domain}/renew`, `DELETE /api/admin/domains/{domain}`, `POST /api/admin/domains/local-only`.
- E-Mail und Staging-Wahl werden gemerkt (neuer Einstellungsbereich `https`).

### 🟣 LEDs: Rot = Senden, Magenta = Empfangen, Grün = Dienst ok
- Statusleiste, RX/TX-Chips und Glühen der Netzkarten: **Empfangen jetzt Magenta** (vorher Grün – nicht von „Dienst ok“ zu unterscheiden),
  **Senden Rot**, **Grün** nur noch für „verbunden / bereit“. Auch „🟣 empfängt“ in der Netzkarte, die aktive Zeile in *Zuletzt gehört* und
  in der FRN-Raumliste. Farben zentral als `--led-tx`, `--led-rx`, `--led-ok` in `crosslink.css`.

### 📚 Doku
- [KONFIGURATION.md → Domains & HTTPS](docs/KONFIGURATION.md#-domains--https), [INSTALLATION.md](docs/INSTALLATION.md#https--domain),
  [SICHERHEIT.md](docs/SICHERHEIT.md#reverse-proxy-davor-empfohlen), [BETRIEB.md → LEDs](docs/BETRIEB.md#leds-in-statusleiste-und-netzkarten), README.
  Neue Screenshots *Domains & HTTPS* und *LEDs*.

## [1.11.0] – 2026-11-25

**🔌 HobbyRadioPortal ohne Token.** Läuft das [HobbyRadioPortal](https://github.com/dhartmann1979/HobbyRadioPortal) auf demselben
Rechner, verwaltet es die Brücke direkt – kein Token anlegen, kopieren und eintragen mehr.
Ausführlich: [docs/SICHERHEIT.md](docs/SICHERHEIT.md#hobbyradioportal-auf-diesem-rechner-ohne-token).

### Was sich ändert
- **API-Tokens sind weg:** Bereich *🔌 Portal-Zugang (API-Token)* unter Benutzer, `GET/POST /api/admin/api-tokens`,
  `DELETE /api/admin/api-tokens/{id}`, `python -m n8crosslink.cli api-token` und `N8X_PORTAL_TOKEN_FILE` im Installer; die Tabelle
  `api_tokens` wird beim Start gelöscht. Unter Benutzer steht stattdessen ein kurzer Hinweis.
- **Als Portal gilt nur ein direkter Aufruf auf diesem Rechner:** Absender und `Host` Loopback (`127.0.0.1`, `::1`, `localhost`),
  Kopfzeile `X-HobbyRadioPortal: 1`, **keine** Proxy-Kopfzeile (`X-Forwarded-For`, `X-Real-IP`, `Forwarded`, `X-Forwarded-Host/-Proto`,
  `Via`, `CF-Connecting-IP`, `True-Client-IP`, `X-Client-IP`). Auch wenn uvicorn die Adresse aus `X-Forwarded-For` übernimmt, bleibt die
  Kopfzeile da – ein vorgetäuschtes „127.0.0.1“ von außen wird so abgelehnt. Die nginx-Vorlage setzt `X-Forwarded-For`.
- **Was das Portal darf, bleibt gleich:** Einstellungen (ohne Web-Adresse/-Port und Update-Quelle), Routing, Vocoder-Klang und Probehören,
  Sprachansage, FRN-Passwort anfordern, ID-Listen & Avatare, Ereignisse, Neustart der Brücke – nie Benutzer, Backup/Neuanfang, System,
  Updates, Aussehen, Export/Import. Im Ereignisprotokoll: `api:HobbyRadioPortal (<Portal-Benutzer>)`.
- **Abschalten:** `N8X_PORTAL_LOCAL=0` in der Umgebung des Dienstes.

### Doku und Tests
- [KONFIGURATION.md](docs/KONFIGURATION.md#-im-hobbyradioportal-verwalten-ohne-token) und [SICHERHEIT.md](docs/SICHERHEIT.md) umgestellt,
  Screenshot *Benutzer* neu.
- `tests/test_portal_local.py` statt `test_api_tokens.py`: Pfade und Einstellungen über das Portal, gesperrte Pfade, Proxy-Kopfzeilen und
  öffentlicher Host abgelehnt, ohne Kennung oder von einem anderen Rechner kein Zugriff, Abschalten.

## [1.10.0] – 2026-11-25

**Installer: Neueinrichtung ohne Rückfragen mit `N8X_SETUP_FILE`.** Bisher ging „ohne Fragen“ nur als Umzug aus einem Backup.
Jetzt kann der Web-Installer des [HobbyRadioPortals](https://github.com/dhartmann1979/HobbyRadioPortal) (ab 0.11.0) N8 Crosslink auch
**frisch installieren** (*Crosslink → ✨ N8 Crosslink neu installieren*). Ausführlich: [docs/INSTALLATION.md](docs/INSTALLATION.md#ohne-rückfragen-neu-einrichten-ab-1100).

### ⌨️ `N8X_SETUP_FILE=/pfad/setup.json`
- Ersetzt die Fragen der Schritte 4–8 (Dashboard, FRN, DMR, Zello, Vocoder). Abschnitte `general`, `frn`, `dmr`, `zello`, `vocoder` mit den
  Feldnamen des Adminportals, dazu `admin_user` und `admin_password`.
- Die Werte laufen durch dieselbe Typprüfung wie im Adminportal (`_coerce`); unbekannte Abschnitte oder Felder brechen mit einer klaren
  Meldung ab, statt still ignoriert zu werden.
- Ein eigener Superadmin-Name ersetzt den Standard-Login `n8schicht/n8schicht`. Ohne Passwort bleibt der Standard-Login, und das
  Dashboard erinnert wie gewohnt ans Ändern.
- Ist der N8schicht-Vocoder gewählt, wird er gleich gebaut. Die nginx-Frage am Ende entfällt (im Portal übernimmt nginx des Portals).
- Kombinierbar mit `N8X_WEB_PORT`, `N8X_LOCAL_LINKS=1` und `N8X_PORTAL_TOKEN_FILE`.
- Die Datei wird mit Rechten 600 an den Dienstbenutzer übergeben und sofort wieder gelöscht.

### ⌨️ `python -m n8crosslink.cli apply-setup DATEI`
- Neuer CLI-Befehl, den der Installer dafür nutzt. Er gibt aus, welche Abschnitte gesetzt wurden und wer Superadmin ist.

### 🧪 Tests
- `tests/test_apply_setup.py`: Abschnitte samt Typen (Ports, IDs, Schalter), Superadmin ersetzt den Standard-Login, fehlerhafte Eingaben
  werden abgewiesen, CLI-Aufruf und `install.sh` (Zweig vorhanden, Syntax in Ordnung).

## [1.9.1] – 2026-11-25

**N8schicht-Vocoder: neue Standard-Abstimmung „N8schicht“ – die im Livebetrieb nach Gehör eingestellten Klangwerte sind jetzt der Standard.**

### 🎚️ Admin → 🎛️ Vocoder → Klang-Einstellungen
Die Grundabstimmung ⭐ *N8schicht* hat neue Werte (in Klammern der bisherige N8schicht-Wert):

| Regler | DroidStar | N8schicht bisher | **N8schicht neu** | Wirkung |
|---|---|---|---|---|
| Lautstärke (Ausgang) | 2,07 | 2,07 | **2,20** | etwas lauter auf FRN/Zello |
| Höhen anheben (Brillanz) | 0,50 | 0,80 | **0,90** | heller, Zischlaute deutlicher |
| Höhen ab (Anteil der Obertöne) | 0,66 | 0,66 | **0,60** | Anhebung setzt etwas früher ein |
| Klarheit (Formantverstärkung) | 0,61 | 0,61 | **0,65** | Vokale klarer, weniger verwaschen |
| Fehlerrahmen überbrücken | 3 | 3 | **4** | ein kaputter Rahmen mehr wird überbrückt, bevor stummgeschaltet wird – ruhiger bei schwachem Signal |
| Tiefen-Filter vor dem Kodieren | 135 Hz | 135 Hz | **150 Hz** | weniger Brummen/Rumpeln von FRN/Zello ins DMR |

Unverändert bleiben: Kompressor aus, Tonhöhen-Übergang 120, Lautstärke-Übergang 160, stimmhaft → stimmlos 80, stimmlos → stimmhaft 90,
Phasenstreuung 0,30, Zischlaute 0,85, Komfortrauschen 1,0, Höhen-Ergänzung 0 dB, Rauschsperre −70 dBFS, Glättung 0,05.

- Wer bisher eigene Werte gesetzt hatte, behält sie. Mit **↺ Eigene Werte löschen** gilt die neue Standard-Abstimmung.
- Die Abstimmung *DroidStar-Original* ist unverändert.
- `docs/VOCODER.md`: Reglertabelle mit den neuen N8schicht-Werten, Hinweis zur Nachschärfung.

## [1.9.0] – 2026-11-24

**Umzug ins HobbyRadioPortal: das verschlüsselte Backup ist das Umzugspaket – der Web-Installer des Portals richtet N8 Crosslink damit
auf seinem Server ein, ohne eine einzige Rückfrage.** Ausführlich: [docs/BACKUP.md](docs/BACKUP.md#umzug-ins-hobbyradioportal) und
die [Umzugsanleitung des Portals](https://github.com/dhartmann1979/HobbyRadioPortal/blob/main/docs/UMZUG.md).

### 📦 Admin → 💾 Backup & Neuanfang → Umzug ins HobbyRadioPortal
- Neuer Abschnitt: Crosslink läuft meist nur im LAN, das Portal kann ihn von seinem Server aus nicht erreichen – deshalb geht der Umzug
  per Datei: **Verschlüsseltes Backup erstellen**, im Web-Installer des Portals im Schritt **🔀 Crosslink** hochladen und dasselbe
  Superadmin-Passwort eingeben. **Hier bleibt alles, wie es ist**, bis du den alten Crosslink abschaltest.

### 🛠️ Installer ohne Rückfragen (für den Umzug)
- `install.sh` liest auf Wunsch alles aus der Umgebung und fragt nichts:
  - `N8X_RESTORE=/pfad/backup.n8xbak` – Backup einspielen (wie „Backup einspielen“ im Installer)
  - `N8X_RESTORE_PASSWORD_FILE=/pfad/datei` – Superadmin-Passwort des Backups (erste Zeile; nie über die Kommandozeile)
  - `N8X_WEB_PORT=8070` – Web-Port auf dem neuen Server (dort belegt das HBlink4-Dashboard meist 8080)
  - `N8X_LOCAL_LINKS=1` – FRN- und DMR-Server auf `127.0.0.1` umstellen (laufen jetzt auf demselben Rechner)
  - `N8X_PORTAL_TOKEN_FILE=/pfad/datei` – API-Token „HobbyRadioPortal“ anlegen und dorthin schreiben (600)
- Falsches Passwort oder kaputte Datei: der Installer bricht mit klarer Meldung ab, statt neu einzurichten.
- Der Rest bleibt wie beim normalen Installieren: Pakete, Dienstbenutzer, venv, Vocoder bauen, Dienste, **Rechte prüfen und korrigieren**.

### ⌨️ Kommandozeile
- `python -m n8crosslink.cli api-token NAME` – legt einen Portal-Token an und gibt ihn einmal aus (nutzt der Installer).

### 🧪 Tests
- `tests/test_api_tokens.py`: Token über die Kommandozeile, ungültiger Name.
- Mit dem Portal geprüft: ein echtes Backup dieser Version wird dort entschlüsselt und gelesen (Manifest, Zahlen); falsches Passwort wird erkannt.

## [1.8.0] – 2026-11-24

**Portal-Zugang: N8 Crosslink lässt sich komplett im HobbyRadioPortal einstellen – und der Titel nennt nur noch die eingeschalteten Netze.**

### 🔌 API-Token (Benutzer → Portal-Zugang)
- Token anlegen (Name), **einmal anzeigen und kopieren**, Liste mit den letzten vier Zeichen, angelegt von/wann, zuletzt benutzt,
  letzte IP, **Widerrufen**. Höchstens 20. Gespeichert nur als SHA-256 (neue Tabelle `api_tokens`, kommt mit ins Backup).
- Anmeldung per `Authorization: Bearer n8x_…` **nur** auf: Einstellungen, Bridge neu starten, Vocoder-Klang (Regler, Profil,
  Probehören), Vocoder testen, Ansage probehören, FRN-Passwort anfordern, Ereignisse, ID-Listen und Avatare aktualisieren,
  serielle Geräte. **Nie:** Benutzer, Token, Backup/Neuanfang/Wiederherstellen, System (Dienste, Server-Neustart, Rechte),
  Updates, Aussehen, Export/Import. Web-Adresse/-Port und Update-Quelle sind auch in den Einstellungen gesperrt.
- Jede Änderung im Ereignisprotokoll als `api:<Name> (<Portal-Benutzer>)`.

### 📋 Einstellungen als Beschreibung
- `GET /api/admin/settings`: alle Einstellungen in acht Bereichen (Allgemein, Sprachansage, Routing, FRN, DMR, Zello, Vocoder,
  ID-Listen & Avatare) mit Art, Grenzen, Hilfetexten, Abhängigkeiten, *Erweitert* und „Neustart nötig“ – im selben Format wie
  HBlink4-FreeRadioID. Passwörter nie im Klartext (`set` sagt, ob eins gespeichert ist).
- `PUT /api/admin/settings {"changes": {…}}`: prüft jeden Wert (Typ, Bereich, Auswahl, JSON) mit verständlicher Meldung, speichert,
  übernimmt Routing, Allgemein, Ansage und ID-Listen sofort und meldet, ob die Bridge neu starten muss.
- Neu: `n8crosslink/settings_schema.py` – ein Test stellt sicher, dass jede Einstellung aus `DEFAULTS` beschrieben ist.

### 🏷️ Titel nur mit den eingeschalteten Netzen
- Untertitel (*FRN · DMR · servername*), Fußzeile und Seitenbeschreibung nennen nur noch die Netze, die an sind – z. B. *FRN · DMR*,
  wenn Zello aus ist. `/api/info` liefert dazu `nets` und `nets_label`; die Seite aktualisiert sich nach dem Speichern.

### 🧪 Tests
- `tests/test_api_tokens.py`: Beschreibung deckt alle Einstellungen ab, Prüfung (Grenzen, Auswahl, JSON, gesperrte Felder),
  Token-Pfade erlaubt/verboten, Passwörter verdeckt, Protokolleintrag mit Portal-Benutzer, Widerrufen, Titel ohne Zello.
  `sim_e2e.py` weiter 57/57.

### 📖 Doku
- [KONFIGURATION.md → Portal-Zugang](docs/KONFIGURATION.md#-portal-zugang-api-token--im-hobbyradioportal-verwalten) mit Screenshot,
  [SICHERHEIT.md → API-Token](docs/SICHERHEIT.md#api-token-für-das-hobbyradioportal).

## [1.7.1] – 2026-11-24

### 🌐 N8 Kit 1.0.1
- Absätze, die im Quelltext über mehrere Zeilen gehen, werden beim Umschalten **DE | EN** als Ganzes übersetzt (vorher Zeile für Zeile,
  deshalb blieben längere Hilfetexte manchmal in der Originalsprache). `n8-kit.js` ist wieder in allen vier N8schicht-Projekten gleich
  (HBlink4-FreeRadioID 1.6.0, adn-frn-server, N8-HotSpot, N8 Crosslink).

## [1.7.0] – 2026-11-24

N8 Crosslink zieht auf **N8 Theme 2** und das **N8 Kit** um – dieselben Bausteine wie HBlink4-FreeRadioID, adn-frn-server und
N8-HotSpot. Wer zwischen den vier Oberflächen wechselt, findet überall dieselben Farbprofile, denselben Sprachumschalter, denselben
Update-Hinweis und dieselbe Updates-Seite – die Grundlage für ein gemeinsames Portal. Ausführlich: [docs/SICHERHEIT.md](docs/SICHERHEIT.md).

### 🎨 N8 Theme 2
- Neue Admin-Seite **🎨 Aussehen** mit dem gemeinsamen Farbeditor: sieben Profile (N8 Night, Ocean, Aurora, Ember, Violet, Graphite,
  Daylight), jede Farbe einzeln, Hintergrundleuchten, Kartenhelligkeit, Rundung, Glasunschärfe, Vorschau mit Lesbarkeits-Prüfung.
  Änderungen sind sofort auf der ganzen Seite zu sehen, **💾 Aussehen speichern** übernimmt sie.
- Das Farbschema steht in der Datenbank (`general.theme`), wird auf dem Server geprüft und schon im Seitenkopf angewendet (kein Flackern).
  Neue Routen: `GET /api/theme`, `POST /api/admin/theme`. Helles Profil *Daylight* mit `n8-light.css`.

### 🌐 Sprache DE | EN
- Umschalter **DE | EN** oben rechts neben *Links*, **Standard Deutsch**. Umschalten ohne Neuladen; die Wahl gilt per Cookie (`n8_lang`)
  für alle N8schicht-Oberflächen auf dem Server. `?lang=en` für Links.
- Englische Texte für Kopfzeile, Statusleiste, Live, Statistik, Netze und das ganze Adminportal (Allgemein mit Sprachansage, FRN, DMR,
  Zello, Routing, Vocoder, ID-Listen & Avatare, Aussehen, Updates, Backup, Benutzer, System) in `n8crosslink/web/static/i18n-crosslink.js`.
  Der gemeinsame Farbeditor bekommt umgekehrt deutsche Texte.
- Statusleiste: Kurz- und Langtext getrennt (*Live-Daten* / *Live*).

### ⬆️ Updates im N8-Kit-Stil
- **Hinweis** unter der Statusleiste: *Update verfügbar: alt → neu* mit **Was ist neu?**, **Jetzt aktualisieren**, **Details**, **Später**
  (einen Tag) – ersetzt das bisherige Banner.
- **Admin → Updates**: gleiche Kachel wie in den anderen Projekten, mit **Letztes Update** (erfolgreich/zurückgenommen) und Protokoll.
- **Fortschritt** statt `confirm()` und Toast: Fenster mit Neuerungen, dann *geladen und eingespielt → Dienst startet neu → Weboberfläche
  wird geprüft*; meldet, wenn `update.sh` die vorige Version wiederhergestellt hat.
- `update.sh` schreibt das Ergebnis jedes Updates nach `data/update.result` (gleiches Format wie der N8 update guard der anderen Projekte).

### 🔐 Sicherheit
- **`/openapi.json` war offen** (nur `/docs` und `/redoc` waren aus) – jetzt 404. Zum Entwickeln `N8_API_DOCS=1`.
- Neue Header bei jeder Antwort: `Content-Security-Policy`, `Strict-Transport-Security` über HTTPS bzw. hinter einem Proxy mit
  `X-Forwarded-Proto: https`, `Permissions-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`,
  `Cross-Origin-Opener-Policy`/`-Resource-Policy` (vorher gar keine). Kein `server: uvicorn` mehr.
- Doku mit Beispielen für **Caddy** und **nginx** als Reverse-Proxy (inklusive WebSocket für Live-Daten und Mithören).

### 🧪 Tests
- `tests/test_web_security.py`: keine API-Doku, alle Header, HSTS hinter Proxy, kein `server`-Header, Prüfung und Speichern des
  Farbschemas (nur mit Login), Kit-Dateien eingebunden. `tests/sim_e2e.py` weiter 57/57.
- `tests/screenshots.py` erzeugt zusätzlich *Aussehen* und die englische Ansicht.

## [1.6.0] – 2026-11-24

### Neu: N8schicht-Vocoder (eigener Fork, Quellen im Repository)
- Der Software-Vocoder heißt jetzt **N8schicht-Vocoder**. Er ist ein Fork des AMBE+2-Codecs aus [DroidStar](https://github.com/nostar/DroidStar) (Doug McLain), Version 1.0.0 auf Basis von DroidStar `fc8e340a61d6`.
- **Quellen liegen im Repository** unter `third_party/n8schicht-vocoder/`, mit Lizenz, Herkunft und Änderungsliste. Installer und Update bauen die Bibliothek `lib/libn8vocoder.so` mit `g++` direkt daraus; GitHub wird dafür nicht mehr gebraucht. Neu gebaut wird nur, wenn sich die Quellen ändern.
- **Läuft auf 32-Bit-ARM** (Raspberry Pi OS armhf, Tinker Board): Die 128-Bit-Multiplikation hat einen portablen Weg ohne Qt; Bitgleichheit ist geprüft. `ambe2_version()` ist ergänzt.
- **Eigener Prozess** (`n8crosslink.ambe_worker`): Stürzt der C-Code ab oder hängt er, startet nur der Vocoder-Prozess neu und die Bridge läuft weiter. Zähler „Neustarts“ und „Fehlrahmen“ (vom Decoder überbrückte Rahmen = Maß für Bitfehler auf Funk).
- **Ende des Durchgangs nicht mehr abgeschnitten:** Der Encoder arbeitet 40 ms verzögert, deshalb werden am Ende jedes Durchgangs nach DMR 2 Stille-Rahmen nachgeschoben.
- `tools/update_n8vocoder.sh` übernimmt neue DroidStar-Stände und spielt die Änderungen wieder ein.

### Neu: Klang-Abstimmung „N8schicht“ – verständlicher, weniger komprimiert, bis 4 kHz
- Gemessen mit ESTOI (Verständlichkeit) und PESQ (Qualität) an 35 deutschen Sätzen von 7 Stimmen. Übernommen wurde nur, was auf zwei getrennten Stimmgruppen besser war.
- **Kompressor (Frame-Limiter) aus:** Er war die Ursache des „komprimierten“ Klangs.
- **Natürlichere Interpolation:** schnellerer Tonhöhen-Übergang (120 statt 160 Samples) und weicherer Übergang stimmhaft → stimmlos (80 statt 50).
- **Höhenanhebung 0,8:** glatter Frequenzgang bis zur AMBE-Grenze bei ≈ 3,65 kHz.
- **Höhen-Ergänzung 3,65–4 kHz** in der Bridge: Rauschen nach der Hüllkurve des Bands 3,0–3,65 kHz. Damit ist das Band bis zur 8-kHz-Grenze von 4000 Hz gefüllt.
- Ergebnis gegenüber DroidStar-Original: ESTOI 0,777 → **0,790**, PESQ 2,78 → **2,85**, mit 2 % Bitfehlern ESTOI 0,751 → **0,768**; Frequenzgang 3,8–4 kHz −20,4 dB → **−2,4 dB**. Messverfahren und Tabelle in `docs/VOCODER.md`.

### Neu: Klang-Popup mit Reglern und Probehören
- Auf der Karte **N8schicht-Vocoder** öffnet **„🎚️ Klang-Einstellungen“** ein Popup: Grundabstimmung (N8schicht / DroidStar-Original) und 17 Regler für Decoder, Nachbearbeitung und Encoder, jeweils mit Erklärung und den Werten beider Abstimmungen. Die Regler **wirken sofort** im laufenden Betrieb.
- **Probehören:** Standardsatz, eigener Text oder **eigene WAV-Datei** durch Encoder → Decoder schicken. Eingang und Ausgang werden nebeneinander abgespielt, dazu Bandbreite, Abweichung je Frequenzband, Pegel, Laufzeit sowie ESTOI/PESQ, falls installiert.
- `tools/vocoder_test.py`: Eingang gegen Ausgang auf der Kommandozeile (WAV in jedem Format, `--compare`, `--set`, Ergebnis-WAVs). Testsätze in `tests/audio/`.

### Geändert
- **Lizenz jetzt GPL-3.0-or-later** (bisher GPL-2.0), damit der GPL-3-Vocoder im Repository liegen darf.
- **Operator-Wechsel per Neuanmeldung entfernt** (aus 1.5.0, hat in der Praxis nicht funktioniert).
- **FRN-Textnachricht privat:** Neues Feld *Textnachricht nur an diese Stationen*. Die Nachricht geht dann nur an diese Rufzeichen (`TM:` mit deren Client-ID), bei den anderen ploppt nichts auf. Leer = öffentlich an alle wie bisher.
- Einstellungen unter *Allgemein* (auch Sprachansage) wirken jetzt **sofort** nach dem Speichern; nur Web-Adresse und -Port brauchen einen Dienst-Neustart.
- Alte Vocoder-Einstellungen (md380-emu, „DroidStar“) werden automatisch auf den N8schicht-Vocoder umgestellt.

### Dashboard
- **Mithören im Kopfmenü:** Der Knopf sitzt jetzt oben neben *Links*. Der kleine Pfeil ▾ rechts daran öffnet die Lautstärke als Dropdown (0–200 %, im Browser gemerkt).
- **Segmentierte Pegelanzeige in der Statusleiste:** Hinter dem Namen der sprechenden Station stehen 20 Segmente à 3 dB (−60 … 0 dBFS, grün/gelb/rot), dazu Spitzenwert und dB-Zahl. Sie ersetzt den Balken in der On-Air-Karte.

### Doku
- `docs/VOCODER.md` neu: jeder Regler erklärt, Messverfahren, Ergebnisse, Test mit WAV-Dateien, Fork-Pflege.
- **Neu `docs/ZELLO.md`:** Zello Schritt für Schritt verbinden (Bridge-Konto, Kanal, Entwickler-Token oder Issuer + Private Key, Zello Work, Felder, Test, Fehlersuche).
- Konfiguration, Installation, Fehlersuche, Technik, Deinstallation und README angepasst; neue Screenshots (Klang-Popup, Probehören, Mithören-Menü, Pegelanzeige).

### Tests
- `tests/test_vocoder.py`: 1-kHz-Ton → 997 Hz, Stille-Rahmen, 300 Zufallsrahmen ohne Übersteuerung, Regler live, Absturz und Neustart des Vocoder-Prozesses.
- Simulation **57/57**, auch mit echtem N8schicht-Vocoder (`N8X_SIM_VOCODER=n8vocoder`), dazu private und öffentliche FRN-Textnachricht.
- Update von 1.5 (DroidStar-Einstellung) auf 1.6 im Installer durchgespielt: umgestellt, gebaut, getestet, Weboberfläche antwortet.

## [1.5.1] – 2026-11-24

### Behoben
- **DMR-ID-Liste wurde nicht geladen:** FreeRadioID liefert `subscriber_ids.csv` inzwischen mit `\n\r` als Zeilenende. Der CSV-Parser brach deshalb ab („new-line character seen in unquoted field“), und Rufzeichen und Namen zu DMR-IDs fehlten. Alle Zeilenende-Varianten werden jetzt vereinheitlicht; geprüft mit der echten Liste (339 677 IDs).

### Update sicherer
- Der Installer prüft am Ende, ob die Weboberfläche **wirklich antwortet** (HTTP auf `/api/info`, bis 45 s), nicht nur, ob der Port offen ist. Wenn nicht, zeigt er `systemctl status` und die letzten 40 Logzeilen.
- **Automatisches Zurücksetzen:** Startet die neue Version beim Update nicht, stellt `update.sh` die vorige Version wieder her und installiert sie erneut, damit das Dashboard erreichbar bleibt. Im Update-Log steht dann „Update auf X fehlgeschlagen – Y wiederhergestellt“; zusätzlich wird `data/update.rollback` geschrieben.
- `install.sh --diagnose` zeigt zusätzlich, ob die Weboberfläche antwortet, und `systemctl status n8crosslink`.

### DMR-Senden geprüft
- Neuer Integrationstest `tests/integration_hblink4.py` gegen ein **echtes HBlink4-FreeRadioID**: FRN → N8 Crosslink → HBlink4 → zweiter Peer. Ohne FreeRadioID-Login kommen alle 48 Pakete an. Mit Secure Login und der Server-Passphrase wird die Bridge Gast und HBlink4 verwirft alles. Im Server-Log steht dann irreführend „Inbound routing denied … not in allowed list [262, …]“, obwohl 262 in der Liste steht.
- Hinweis direkt am DMR-Passwortfeld im Adminportal.

## [Doku] – 2026-11-24
- Fehlersuche und Konfiguration: „Von DMR kommt alles an, nach DMR geht nichts“. Bei HBlink4-FreeRadioID mit Secure Login wird die Bridge mit der lokalen Passphrase zum FreeRadioID-Gast und darf nur in die Gast-Talkgroups senden. Mit Log-Befehl und drei Lösungen.

## [1.5.0] – 2026-11-24

### Neu: FRN-Operator-Wechsel (Standard aus)
- FRN überträgt Operator (`<ON>`) und Beschreibung (`<DS>`) nur bei der Anmeldung. Mit der neuen Option **„Operator-Wechsel“** meldet sich die Bridge bei jedem Durchgang aus DMR/Zello mit **Rufzeichen und Name der sprechenden Station** neu an, z. B. `DO1TEST, Tobias`. Die Beschreibung wird aus einer Vorlage gesetzt (Standard `via {quelle} {detail}` → `via DMR TG 262 Deutschland · TS2`).
- Der Ton wird während der Neuanmeldung gepuffert (bis 10 s) und danach vollständig gesendet. Nach einer einstellbaren Ruhezeit (Standard 10 s) geht es zurück zum eigenen Operator. Spricht dieselbe Station vorher erneut, bleibt die Anmeldung bestehen. Spricht gerade jemand auf FRN, wird der Rückwechsel verschoben.
- **Automatischer Rückfall:** Lehnt der Server den fremden Operator ab, meldet sich die Bridge sofort wieder normal an, sendet den gepufferten Ton und schaltet die Option bis zum nächsten Neustart ab.
- **„🧪 Operator-Wechsel testen“** im FRN-Adminbereich: meldet einmal als `DL0TEST, N8 Crosslink Test` an und wieder zurück. Ein Status-Popup zeigt, ob der Server das mit dem Konto annimmt.
- Ein gewollter Wechsel erzeugt weder „Verbindung verloren“ noch Watchdog-Aktionen; im Status steht „als DO1TEST, Tobias“.

### Neu: Sprachansage des Rufzeichens (Standard aus)
- Am Anfang eines Durchgangs sagt eine Computerstimme (espeak-ng, offline) das Rufzeichen an, danach folgt der Ton. Wählbar je Zielnetz (FRN/DMR/Zello): Buchstaben oder NATO-Alphabet, eigener Text (`{call}`, `{name}`), höchstens alle X Minuten je Station, Tempo, Lautstärke, Pause.
- Die Ansage wird im gleichmäßigen 20-ms-Takt vor den Live-Ton gesetzt (kein Paket-Burst ins Zielnetz). Ansagen werden zwischengespeichert. Folgt direkt der nächste Durchgang, wird der Rest sofort ausgegeben.
- **„▶ Ansage anhören“** unter *Allgemein* spielt die Ansage mit den Formularwerten im Browser ab.
- Der Installer installiert `espeak-ng` mit (auch beim Update).

### Tests & Doku
- Simulation um 11 Prüfungen erweitert (jetzt **64/64**; ab 1.6.0 ohne Operator-Wechsel **57/57**): Neuanmeldung mit Stations-Operator und Beschreibung, Ton unter fremdem Operator, Rückwechsel, kein Verbindungsverlust-Ereignis, Ablehnung → Rückfall mit Ton, Testknopf (Annahme/Ablehnung), Ansage vor dem Ton, NATO-Text.
- Doku: Konfiguration (Abschnitte Operator-Wechsel und Sprachansage), README, Screenshots.

## [1.4.0] – 2026-11-24

### Neu: DroidStar-Vocoder statt md380-emu
- **Software-Vocoder aus [DroidStar](https://github.com/nostar/DroidStar)** (Doug McLain): AMBE+2 half-rate für DMR, Encoder und Decoder über die C-Schnittstelle `ambe2.h`. Er läuft **nativ auf x86 und ARM direkt in der Bridge** (ctypes, eigener Arbeitsthread). Es gibt kein qemu, keinen Zusatzdienst und kein UDP mehr, also auch keine verlorenen oder verschobenen Rahmen.
- Unter 1 ms je 20-ms-Rahmen (Encode + Decode) auf x86. Encoder und Decoder werden bei jeder neuen Übertragung zurückgesetzt; der Decoder überbrückt kaputte Rahmen.
- **Nicht im Repository enthalten:** Installer und Update laden einen festen, geprüften Stand der DroidStar-Quellen (`fc8e340a61d6`). Daraus bauen sie nur den Codec, ohne Qt: `/opt/n8crosslink/lib/libambe2.so`, root, 644. Neu gebaut wird nur, wenn sich der Stand ändert oder der Test fehlschlägt.
- Bauen im Webinterface: **Admin → 🎛️ Vocoder → „🔨 DroidStar-Vocoder bauen / aktualisieren“**; von Hand mit `sudo /opt/n8crosslink/install.sh --build-vocoder`. Neue sudo-Freigabe statt `--install-md380`.
- **Vocoder-Test verbessert:** 1-kHz-Ton über 25 Rahmen. Angezeigt werden Laufzeit je Rahmen und die zurückgelieferte Frequenz; beim DroidStar-Vocoder muss sie bei 1 kHz liegen.
- `install.sh --diagnose` zeigt den Stand des DroidStar-Vocoders und ob md380-emu noch vorhanden ist.

### Entfernt: md380-emu
- Die Betriebsart md380-emu entfällt. Eine bestehende md380-Einstellung wird beim Update **automatisch auf DroidStar umgestellt**; alte `md380_*`-Einstellungen werden aus der Datenbank gelöscht.
- **md380-emu wird deinstalliert:** Dienst stoppen und deaktivieren, Unit-Datei löschen, Paket entfernen (`apt purge md380-emu`), `/opt/md380-emu` löschen, sudo-Freigaben entfernen. Die DVSwitch-Paketquelle wird nur entfernt, wenn keine anderen DVSwitch-Pakete mehr installiert sind. `qemu-user-static` bleibt; der Installer nennt den Befehl zum Entfernen.
- `systemd/md380-emu.service` und der md380-Watchdog-Neustart aus 1.3.1 sind entfallen. Der Watchdog öffnet jetzt jeden Vocoder bei Ausfall neu.
- Deinstallation: entfernt auch die DroidStar-Quellen in `/usr/local/src/n8crosslink-droidstar`.

### Sonstiges
- Update-Dienst darf bis zu 30 Minuten laufen (Bauen auf langsamen Raspberry Pis).
- Tests: `tests/test_vocoder.py` prüft den DroidStar-Vocoder (1-kHz-Ton → 997 Hz, Stille-Rahmen aus dem DMR-Burst → Stille, 30 parallele Aufrufe in Reihenfolge). Die Simulation läuft mit `N8X_SIM_VOCODER=droidstar` komplett mit dem echten Vocoder (DMR→FRN mit echtem AMBE-Ton) – 53/53.
- Doku: `docs/VOCODER.md` neu geschrieben; Installation, Betrieb, Fehlersuche, Deinstallation, Migration, README und Vocoder-Screenshot angepasst.

## [1.3.1] – 2026-11-24

### Behoben: Vocoder instabil (md380-emu)
- **Ursache:** Das AMBE3000-Paketformat hat keine Sequenznummer. Antworten wurden der ältesten offenen Anfrage zugeordnet. Ein verlorenes oder verspätetes UDP-Paket von md380-emu verschob die Zuordnung dauerhaft um einen Rahmen → Roboterstimme, Knacken, Aussetzer bis zum Neustart. Im Test mit Paketverlust waren 97 von 120 Rahmen falsch zugeordnet.
- **Lockstep** bei md380-emu und AMBEserver: immer nur eine Anfrage unterwegs.
- **Neuer UDP-Socket nach jedem Timeout**: verspätete Antworten landen am alten Socket und werden verworfen. Im selben Test jetzt **0 falsch zugeordnete Rahmen**.
- **Ein Wiederholungsversuch** bei verlorenem Paket.
- USB-Stick: nach einem Timeout werden offene Anfragen verworfen und neu synchronisiert.

### Neu
- **Watchdog startet md380-emu neu**: Antwortet der lokale md380-emu länger als 20 s nicht, startet die Bridge den Dienst über die sudo-Freigabe neu und verbindet sich neu (Ereignis im Log, Zähler „Neustarts“).
- Neue Einstellungen unter *Vocoder*: *Antwortzeit je Rahmen (ms)*, *Watchdog: neu starten nach (s)*, *Hängenden md380-emu-Dienst automatisch neu starten*.
- Vocoder-Status zeigt zusätzlich Wiederholungen, verspätete Antworten und Dienst-Neustarts.

### Doku & Tests
- `docs/VOCODER.md`: Abschnitte „Stabilität“ und „Alternativen zu md380-emu“ (USB-Stick, md380-emu nativ auf einem Raspberry Pi über das Netz, AMBEserver).
- Neuer Test `tests/test_vocoder.py` mit absichtlich verlorenen und verspäteten Antworten; Simulation weiter 53/53.

## [1.3.0] – 2026-11-24

### Neu: FRN-Passwort anfordern
- Knopf **„📧 Passwort anfordern“** im FRN-Adminbereich. Registriert die Station beim FRN-System-Manager (`IG:`-Befehl, gleiches Format wie das SvxLink-Skript `frn-register`); das Passwort kommt per E-Mail.
- Nimmt die Werte direkt aus dem Formular (auch ungespeichert) und prüft sie vor dem Senden: Rufzeichen + Name, E-Mail, Band/Kanal („PC Only“, „Crosslink“ oder Frequenzformat), Land, Ort („Ort - Ortsteil“), keine spitzen Klammern.
- **Status-Popup** mit Fortschritt (Spinner) und Ergebnis: angenommen (`OK`), bereits registriert (`NU`), Eingaben prüfen, keine Verbindung/Antwort, abgelehnt (mit Antwortcode). Jede Anforderung erscheint in den Ereignissen.
- System Manager einstellbar (Standard `sysman.freeradionetwork.eu:10025`) für eigene FRN-Netze; Schutz gegen Mehrfachklicks (1 Anforderung pro Minute).
- Wiederverwendbares Status-Popup für weitere Admin-Aktionen.

### Tests & Doku
- Simulation mit Fake-System-Manager: OK, NU, ungültige Eingaben (nichts gesendet), Server nicht erreichbar – jetzt **53/53 Prüfungen**.
- Doku (Konfiguration → FRN-Passwort anfordern), README und neuer Screenshot.

## [1.2.2] – 2026-11-24

### Behoben
- **md380-emu startete nicht (Debian 13):** md380-emu wird jetzt so gestartet wie bei DVSwitch – über `qemu-arm-static` mit `-S 2470`. Bevorzugt wird das `qemu-arm-static`, das neuere DVSwitch-Pakete in `/opt/md380-emu/` mitbringen, weil das System-qemu 10 unter Debian 13 md380-emu abstürzen lässt. Danach System-qemu, zuletzt direkt (ARM). Ungültige Startvarianten (`2470`, `-p 2470`) entfernt; jede Variante wird mit einem echten Encode/Decode-Test geprüft, Fehlversuche zeigen die Logzeile.
- **Sicherheit md380-emu:** Der Dienst läuft jetzt als Benutzer `n8crosslink` statt als root (mit `NoNewPrivileges`, `ProtectSystem=strict`). `/opt/md380-emu` wird auf root gesetzt – dort lag ein `qemu-arm-static`, das einem normalen Benutzer gehörte und vom root-Dienst ausgeführt wurde.

### Neu
- **Zello-Schlüssel nur noch in der Datenbank:** `zello*.key`/`zello*.pem` im Programm-, Daten- oder Quellordner werden bei Installation, Update und Berechtigungsprüfung automatisch erkannt → an einen sicheren Ort verschoben (nur root) → in SQLite übernommen → per Fingerabdruck gegengeprüft → mit `shred` gelöscht. Neue CLI-Befehle `import-zello-key` (prüft, ob es ein gültiger PEM-Private-Key ist) und `zello-key-info` (zeigt nur den Fingerabdruck).
- **Diagnose:** `sudo /opt/n8crosslink/install.sh --diagnose` – System, Version, Dienste, Web-Port mit Bind-Test unter den echten Dienst-Rechten, md380-emu-Startzeile, Vocoder-Test, Zello-Schlüssel-Fingerabdruck, sudo-Freigaben, letzte Logzeilen; ohne Passwörter.
- Nach jeder Installation/jedem Update prüft der Installer, ob die Weboberfläche wirklich auf ihrem Port lauscht, und zeigt sonst das Log.

## [1.2.1] – 2026-11-24

Fehlerbehebung: Dienst startete mit Web-Port 80 nicht.

### Behoben
- **Start mit Port unter 1024:** Die Bridge läuft ohne root-Rechte und durfte deshalb Port 80 nicht öffnen (`[Errno 13] … permission denied`). Der Dienst erhält jetzt ausschließlich das Recht `CAP_NET_BIND_SERVICE` (`AmbientCapabilities`), damit funktionieren auch Ports wie 80. Der Installer erklärt das bei der Port-Abfrage und weicht auf einen freien Port aus, wenn 80 schon belegt ist (z. B. durch nginx/Apache).
- **Schlüsseldateien nicht mehr weltlesbar:** Die Berechtigungsprüfung hat alle Dateien in `/opt/n8crosslink` auf 644 gesetzt – dadurch wurde z. B. eine dort abgelegte `zello.key` für alle Benutzer lesbar. Private Schlüssel (`*.key`, `*.pem`, `*.p12`) werden jetzt erkannt, auf 600 gesetzt und gemeldet. Der Installer bietet nach dem Import des Zello-Schlüssels an, die Datei zu löschen (der Schlüssel liegt in der Datenbank und im verschlüsselten Backup).

### Doku
- Fehlersuche: Eintrag zu `Errno 13` und Anleitung zum Start von Hand, damit die eigentliche Fehlermeldung sichtbar wird.

## [1.2.0] – 2026-11-24

Mithören, verschlüsseltes Backup, geplante Deinstallation, vollständige Software-Vocoder-Installation und komplettes Site-Icon-Set.

### 🎧 Mithören (nur angemeldete Admins)
- Knopf „Mithören“ mit Lautstärkeregler in der On-Air-Karte; der Ton der aktiven Durchsage kommt aus jedem Netz (FRN, DMR, Zello).
- Eigener WebSocket `/ws/audio`, geschützt per Login-Cookie: Ohne Anmeldung wird die Verbindung abgelehnt, beim Abmelden endet sie. 8 kHz / 16 Bit, im Browser mit 250-ms-Jitterpuffer über Web Audio abgespielt.
- Statusleiste zeigt „🎧 Mithören“, solange aktiv.

### 💾 Verschlüsseltes Backup & Wiederherstellung
- **Alles in einer Datei** (`.n8xbak`): Einstellungen inkl. Zugangsdaten, Benutzer, Last Heard, Statistik, Ereignisse, ID-Listen, Talkgroups, Avatare.
- **Kein Klartext:** Die gesamte Datei inkl. Manifest ist mit AES-256-GCM verschlüsselt. Der Schlüssel wird per scrypt aus dem **Superadmin-Passwort** abgeleitet. Deutliche Hinweise im Webinterface, im Installer, in `uninstall.sh` und in der Doku: Passwort im Passwortsafe aufbewahren.
- Webinterface (Admin → 💾 Backup & Neuanfang, nur Superadmin, Passwort erneut): Backup herunterladen, Backup prüfen (Datum, Version, Umfang), wiederherstellen.
- CLI `cli backup` / `cli restore`; der Installer bietet bei Neuinstallation das Einspielen eines Backups an.

### ♻️ Deinstallation & Neuanfang
- Zurücksetzen im Webinterface in drei Stufen: Verlauf, Einstellungen, alles (danach Standard-Login).
- Neues `uninstall.sh`:
  - „Daten behalten“ oder „komplett entfernen“, Backup vorher anbieten
  - entfernt Dienste, Update-Auslöser, sudo-Freigaben und nginx-Konfiguration, optional auch Zertifikat, Dienstbenutzer und Quellcode
  - md380-emu und DVSwitch-Paketquelle nur auf Nachfrage
  - **schaltet die vom Installer abgeschalteten alten Dienste (SvxLink, Bridges) wieder ein**
  - Optionen `--keep-data`, `--purge`, `--yes`, `--no-backup`
- Neue Doku `docs/DEINSTALLATION.md`.

### 🧠 Software-Vocoder md380-emu – vollständige Installation
- DVSwitch-Paketquelle über `dvswitch.org/bookworm` für Debian 12/13, Raspberry Pi OS und Ubuntu 22.04/24.04 (bisher wurde der jeweilige Codename aufgerufen und lief bei Trixie/Noble ins Leere). Debian 11 nutzt `bullseye`.
- Auf x86 automatisch `qemu-user-static` + `binfmt-support`; Ausführrechte werden gesetzt.
- Der Paket-Dienst wird bevorzugt, sonst eigener Dienst mit automatischem Durchprobieren der Startvarianten.
- **Echter Funktionstest** (Encode/Decode über UDP 2470) statt Annahme; neue CLI `cli vocoder-test`.
- Im Webinterface: **„md380-emu installieren / reparieren“** (über sudo, `install.sh --install-md380`); bei Update und Wiederherstellung wird md380-emu nachinstalliert, wenn er eingestellt, aber nicht vorhanden ist.

### 🖼️ Site-Icons (für alle N8schicht-Repos)
- Komplettes Set: `favicon.ico` (16/32/48), PNG-Favicons, vereinfachtes Favicon-SVG für kleine Größen, `apple-touch-icon` (180 px, randlos), PWA-Icons 192/512, maskable 512, Open-Graph-Vorschau 1200×630, `site.webmanifest`, Theme-/Tile-Farben.
- Ausgeliefert auch unter den Standardpfaden `/favicon.ico`, `/apple-touch-icon.png`, `/site.webmanifest`.
- Wiederverwendbares Skript `tools/make_icons.py` und Doku `docs/BRANDING.md` für die anderen N8schicht-Repositories.

### Tests & Doku
- Simulation auf **49 Prüfungen** erweitert: Mithören-Audio, Backup ohne Klartext, falsches Passwort, Zurücksetzen, Wiederherstellen.
- Live geprüft: Ohne Login wird Mithören abgelehnt, mit Login kommt Audio an; Backup-Download und -Prüfung funktionieren über die Web-API; alle Icon-Pfade antworten.
- Neue Doku `BACKUP.md`, `DEINSTALLATION.md`, `BRANDING.md`; `VOCODER.md`, `INSTALLATION.md`, `KONFIGURATION.md` und README aktualisiert, neue Screenshots.

## [1.1.0] – 2026-11-24

Watchdogs, alle FreeRadioID-Listen, Talkgroup-Namen, Avatare, Updates per Knopf und volle Bedienung über das Webinterface.

### Watchdogs – Verbindungen bauen sich selbst wieder auf
- **Bridge-Watchdog** (alle 10 s): stirbt die Verbindungsschleife eines Netzes, wird es sofort neu aufgebaut; ist ein Netz länger als die *Watchdog-Zeit* (Standard 120 s, einstellbar) offline, wird es komplett neu aufgebaut (neue Sockets, neue DNS-Auflösung).
- **Vocoder-Watchdog**: antwortet md380-emu/USB-Stick/AMBEserver 60 s nicht, wird er neu geöffnet (z. B. nach Ab- und Anstecken des Sticks).
- **systemd-Watchdog**: Dienst läuft als `Type=notify` mit `WatchdogSec=60` – hängt die Bridge, startet systemd sie neu.
- FRN: TCP-Keepalive, sauberes Erkennen getrennter Verbindungen; Zello: Kanal „offline“ löst Neuverbindung aus.
- Jede verlorene und wiederhergestellte Verbindung erscheint in den Ereignissen; unter *Netze* stehen Wiederverbindungen, Neuaufbauten, letzter Grund und online/offline seit.

### ID-Listen
- Alle Listen der **FreeRadioID.net-API**: `subscriber_ids.csv` (alle IDs inkl. RadioID.net, Ersatz `.json`, dann RadioID.net), `local_subscriber_ids.json` (registrierte IDs, Ersatz `.csv`) und die Einzelabfrage `dmr/user/?id=` für unbekannte IDs – deren Name erscheint noch während der Durchsage.
- **Talkgroup-Namen** aus `github.com/dhartmann1979/n8schicht/…/talkgroup_ids.json` – im On Air, Last Heard und auf der DMR-Karte (z. B. „TG 262 Deutschland“).
- Aktualisierung **1× täglich** und per Knopf; Stand und Anzahl im neuen Adminbereich *🗂️ ID-Listen & Avatare*.
- **FRID**-Kennzeichen für bei FreeRadioID registrierte Stationen.
- Behoben: Die FreeRadioID-CSV hat keine Kopfzeile – bisher ging die erste Zeile verloren und das Land landete in der falschen Spalte.

### Avatare
- **In SQLite zwischengespeichert** (auf 192 px WebP verkleinert), **1× täglich** oder per Knopf neu geladen.
- DMR: FreeRadioID-Profilbilder, der graue Platzhalter wird erkannt.
- FRN: Rufzeichen → DMR-ID → FreeRadioID-Bild.
- **Zello**: Die Channel API liefert keine Profilbilder – daher eigene Bilder per Upload im Adminportal, optional eine URL-Vorlage mit `{username}` und automatische Zuordnung, wenn der Zello-Name ein Rufzeichen enthält.
- Avatare in On Air, Last Heard, FRN-Raumliste und Statistik.

### Updates
- **Updateprüfung stündlich zur vollen Stunde** gegen GitHub; Banner „Update verfügbar“ mit Änderungen aus dem Changelog.
- **„Update jetzt“** im Webinterface (Admin → ⬆️ Updates oder Banner): startet `n8crosslink-update.service` als root, Fortschritt und Protokoll im Adminportal, das Dashboard lädt nach dem Neustart automatisch.

### Alles über das Webinterface (sudo)
- Neues `/etc/sudoers.d/n8crosslink` mit ausschließlich einzeln freigegebenen Befehlen, vor dem Einspielen mit `visudo` geprüft, bei jedem Update neu erzeugt.
- Admin → 🛠️ System: Dienste (N8 Crosslink, md380-emu, erkannte alte Dienste wie svxlink/mmdvm_bridge/Zello-Bridge) starten, stoppen, neu starten, Autostart an/aus; Berechtigungen prüfen; Server-Neustart (nur wenn bei der Installation erlaubt).

### Berechtigungen
- Installer und Update **prüfen und korrigieren die Berechtigungen** jedes Mal (auch per Knopf und mit `install.sh --fix-perms`): Programm, venv und Skripte gehören root und sind für den Dienst nur lesbar, `data/` gehört dem Dienst (750, Datenbank 640), systemd-Units 644, Gruppe `dialout` bzw. Gerätegruppe des USB-Sticks.
- **Sicherheit:** In 1.0.0 gehörte `update.sh` dem Dienstbenutzer – da es jetzt als root läuft, ist es root-eigen und schreibgeschützt.

### Login
- **Standard-Login `n8schicht` / `n8schicht`** beim ersten Start (statt Superadmin-Abfrage); das Dashboard erinnert per Banner ans Ändern. Der Installer bietet an, gleich ein eigenes Passwort zu setzen.

### Tests & Doku
- Simulation auf **43 Prüfungen** erweitert: ID-Listen im FreeRadioID-Format, Talkgroups, Avatar-Cache/Refresh/Upload, Verbindungsabbrüche (FRN getrennt, DMR-Schleife abgestürzt, Zello weg) mit Watchdog, Updateprüfung.
- Neue Doku `docs/BETRIEB.md`, aktualisierte Installations-, Konfigurations- und Fehlersuche-Seiten, neue Screenshots (ID-Listen & Avatare, Updates, System, Hinweis-Banner).

## [1.0.0] – 2026-11-24

Erste Version: FRN, DMR und Zello in einer Python-Bridge mit Dashboard und Adminportal im Die-N8schicht-Design. Löst die SvxLink-FRN↔DMR-Kette (SvxLink + Analog_Bridge + MMDVM_Bridge) und die bisherige Zello-Bridge ab.

### Bridge
- **3-Wege-Routing** FRN ↔ DMR ↔ Zello, alle sechs Richtungen einzeln schaltbar, Änderungen wirken sofort.
- **Sendeerkennung ohne VOX**: Beginn/Ende kommen aus den Protokollen (FRN-Sprachpakete + Timeout wie SvxLink, DMR Voice-Header/Terminator, Zello `on_stream_start`/`on_stream_stop`). Der Pegel dient nur der Anzeige.
- **Schleifenschutz**: eine aktive Quelle, gleichzeitige Durchsagen anderer Netze werden blockiert und protokolliert; Sperrzeit nach jeder Aussendung; ein Netz, dessen Sendepuffer noch läuft, nimmt nichts an; Time-Out-Timer.
- **Stationsnamen auf allen Seiten**: FRN-Sprecher aus der Raumliste, DMR-Rufzeichen aus der ID-Datenbank (FreeRadioID, Ersatz radioid.net) und aus empfangenem Talker Alias, Zello-Benutzername. Weitergabe als DMR Talker Alias (Embedded LC, FLCO 0x04–0x07, abwechselnd mit dem Voice-LC) und als Zello-Textnachricht; optional als FRN-Textnachricht (experimentell).

### FRN
- Eigener FRN-Client in Python (Protokoll nach SvxLink ModuleFrn): Login als Client-Typ *Crosslink*, Raumliste, Polling/Keepalive, Backup-Server, automatische Wiederverbindung mit Backoff.
- Senden mit `TX0` → Freigabe abwarten → `TX1` + GSM WAV49 (325 Byte / 200 ms) → `RX0`; ohne Freigabe wird verworfen und gemeldet.

### DMR
- HomeBrew-Peer für HBlink4/FreeDMR: RPTL/RPTK/RPTC (302 Byte)/RPTO, Ping/Pong, Neu-Login bei Ausfall, MSTNAK/MSTCL-Behandlung.
- Vollständige Burst-Erzeugung: Voice-LC-Header, Superframes mit Sync/EMB/Embedded LC, Terminator – FEC (BPTC 196/96, RS 12/9, Golay 20/8, QR 16/7, Embedded LC 128/77) als Port aus MMDVMHost und gegen dmr_utils3 geprüft.
- Fester 60-ms-Sendetakt mit einstellbarem Vorpuffer, Lücken werden mit AMBE-Stille gefüllt.
- Optional DMRA-Pakete (standardmäßig aus, da HBlink4 darauf mit MSTNAK antwortet).

### Zello
- Zello Channel API über WebSocket: Entwickler-Token, Issuer + Private Key (JWT RS256) oder Zello Work; Refresh-Token bei Wiederverbindung.
- Opus 16 kHz / 60 ms mit FIR-Resampler, Senden im Takt mit Vorpuffer.

### Vocoder
- Im Adminportal wählbar: **md380-emu** (UDP 2470), **USB-Stick** (ThumbDV, DVstick 30, DV3000 direkt seriell) oder **AMBEserver** (UDP 2460); Testmodus ohne Vocoder.
- Init (Reset, Rate 33, Produkt-ID, Version), Gesundheitsprüfung alle 20 s, Test-Knopf mit Laufzeitmessung, Suche nach USB-Geräten.

### Dashboard & Adminportal
- Look 1:1 wie dmr.die-n8schicht.de / frn.auf-der-nachtschicht.de: Glas-Header mit Tabs, Statusleiste (Live, FRN, DMR, Zello, Vocoder), Kennzahlen, On-Air-Karte mit Pegel und Laufzeit, Netzkarten mit RX/TX und aktuellem Sprecher, Last Heard, FRN-Raumliste, Ereignisse.
- Statistik (Heute, 24 h, 7/30/90 Tage): Durchgänge, Sendezeit, Stationen, Blockiert, Aktivität pro Netz, aktivste Stationen, Tagesverlauf.
- Adminportal: Allgemein, Routing-Matrix, FRN, DMR, Zello, Vocoder, Benutzer, System (Bridge-/Dienst-Neustart, ID-Datenbank, Export/Import, Ereignisprotokoll).
- Superadmin-Einrichtung beim ersten Aufruf, Passwörter als PBKDF2-SHA256, Sitzungs-Cookies.
- Neues Logo „N8 Crosslink“ im Stil der N8schicht-Logos (Mond, Antenne, N8, Dreieck FRN·DMR·Zello, Pill „CROSSLINK“).

### Installation
- Geführter Installer in 9 Schritten inkl. Superadmin, aller drei Netze und Vocoder-Auswahl, md380-emu-Einrichtung, Erkennung und optionales Abschalten alter Dienste (svxlink, mmdvm_bridge, analog_bridge, zello), optional nginx + Let's Encrypt.
- `update.sh` (behält Einstellungen), `uninstall.sh` (sichert die Datenbank auf Wunsch), systemd-Dienst mit eigenem Benutzer.

### Tests
- `tests/sim_e2e.py`: Ende-zu-Ende-Simulation mit Fake-FRN-Server, Fake-HBlink, Fake-Zello und Fake-AMBE3000 – 28 Prüfungen (inkl. direkt aufeinanderfolgender Durchsagen ohne Stream-Überlappung).
- `tests/test_fec.py`: DMR-FEC bitgenau gegen dmr_utils3 (200 Zufalls-LCs + EMB-Muster).
- `tests/demo_server.py` + `tests/screenshots.py`: Demo-Betrieb und automatische Doku-Screenshots.
