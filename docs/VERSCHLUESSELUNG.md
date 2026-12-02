# 🛡️ Verschlüsselung – Datenbank und Verbindungen zu den N8-Systemen

[← Übersicht](../README.md)

Seit **1.34.0** zeigt N8 Crosslink unter **Admin → 🖥️ System → 🛡️ Verschlüsselung** auf einen Blick, wie jede Verbindung geschützt ist,
und verschlüsselt auf Wunsch die eigene **SQLite-Datenbank** mit SQLCipher (**N8 DB-Crypt** – derselbe Baustein wie im ADN-FRN-Server).

![Verschlüsselung](screenshots/admin-verschluesselung.png)

## 🔗 Was ist wie geschützt?

| Verbindung | Gegenstelle | Schutz | Bemerkung |
|---|---|---|---|
| 🌐 Webinterface | Browser | **HTTPS** über die eigene Domain (nginx, Let's Encrypt), HSTS | Mit „🛡️ Nur noch über HTTPS“ antwortet der Web-Port nur noch auf dem Rechner selbst – sonst ist er im LAN zusätzlich unverschlüsselt erreichbar (die Übersicht warnt dann) |
| 📰 Live-Daten fürs N8-Portal (Abfrage + Push) | N8-Portal (adn-frn-server) | **HTTPS + Ende-zu-Ende** mit dem Sync-Schlüssel: scrypt, SHAKE-256-Schlüsselstrom, HMAC-SHA-256; jede Nachricht nur einmal gültig, höchstens 5 Minuten alt | Der Sync-Schlüssel selbst reist nie über das Netz. Selbst über `http://` bleibt der Inhalt verschlüsselt und signiert |
| ⚖️ Impressum, Datenschutz & 📰 Ticker | N8-Portal | **HTTPS**, Zertifikat geprüft | `http://` nur für `localhost` |
| 📻 FRN Master & Backup erkennen | Dashboard des ADN-FRN-Servers | **HTTPS**, Zertifikat geprüft (**neu in 1.34.0**) | Die Antwort entscheidet, wohin sich der Crosslink mit dem FRN-Konto anmeldet. `http://` gibt es nur noch für Server im eigenen Netz (private Adressen, localhost) – unterwegs kann so niemand einen falschen „Master“ unterschieben |
| 💬 Zello | zello.io / zellowork.io | **wss://** (WebSocket über TLS) | `ws://` wird als offen markiert |
| ⬆️ Updates, 🗂️ ID-Listen & Avatare | github.com, freeradioid.net | **HTTPS**, Zertifikat geprüft | |
| 📻 FRN-Sprechfunk | FRN-Server | 📜 FRN-Protokoll (TCP) ohne Verschlüsselung | FRN kennt keine Verschlüsselung – alle FRN-Clients und -Server sprechen es so |
| 📡 DMR (HomeBrew) | HBlink4 / FreeDMR | 📜 HBP über UDP ohne Verschlüsselung; das Passwort geht nur als SHA-256-Antwort, nie im Klartext | HBP kennt keine Verschlüsselung |
| 🎛️ AMBEserver | AMBEserver im LAN | 📜 UDP ohne Verschlüsselung | Auf demselben Rechner (`127.0.0.1`) verlässt nichts den Rechner |

📜 = das Protokoll der Gegenstelle kennt keine Verschlüsselung. Der Crosslink spricht es unverändert, damit er mit **jedem** FRN- und
DMR-Server funktioniert. Verschlüsseln ließe sich das nur auf beiden Seiten, z. B. mit einem **WireGuard-Tunnel** vom Crosslink zum
DMR-/FRN-Server – dafür braucht es dort eine Gegenstelle (siehe [Was die anderen N8-Systeme dafür brauchen](#-was-die-anderen-n8-systeme-dafür-brauchen)).
Die **Zugangsdaten** für diese Netze liegen mit DB-Crypt verschlüsselt in der Datenbank.

## 🔐 Datenbank verschlüsseln (N8 DB-Crypt)

Die Datenbank `data/crosslink.db` enthält alles: die Zugangsdaten für FRN, DMR und Zello (Passwörter, Zello-Private-Key), den
Sync-Schlüssel fürs Portal, Benutzer (Passwörter nur als PBKDF2-Hash), Last Heard und Statistik. Verschlüsselt ist eine Kopie der Datei
ohne den Schlüssel nicht lesbar – Snapshots, Kopien, eine ausgebaute SD-Karte, eine Datei im Support-Fall.

| | |
|---|---|
| Verfahren | SQLCipher 4 (AES-256-CBC je Seite, HMAC-SHA512, PBKDF2 im SQLCipher-Format); das WAL ist mit verschlüsselt |
| Schlüssel | `scrypt(Salz, "N8schicht/SQLCipher/v1/n8crosslink", N=2^15, r=8, p=1)` → 256 Bit |
| Schlüsseldatei | `data/.dbkey` (JSON, 600, gehört `n8crosslink`) – damit startet der Dienst ohne Eingabe |
| Salz | **wird nirgends gespeichert** – es ist dein Wiederherstellungsschlüssel |
| Gleiches Salz in allen N8-Systemen? | Erlaubt: jedes System leitet daraus seinen **eigenen** Schlüssel ab (anderes Kennwort in der Ableitung) |
| Schützt nicht gegen | root auf dem laufenden Rechner (der Dienst braucht den Schlüssel ja) |

### Neue Installation: verschlüsselt ab dem ersten Start

`install.sh` installiert SQLCipher (fertiges Paket für amd64/arm64, auf dem Raspberry Pi armhf wird es einige Minuten gebaut) und fragt
in Schritt 3, **bevor** die Datenbank entsteht:

```
? Datenbank verschlüsseln? (empfohlen) [J/n]
     1) Salz erzeugen lassen (empfohlen, 40 Zeichen in 8 Gruppen, ohne 0/O und 1/I)
     2) eigene Phrase (mindestens 20 Zeichen, zählt genau so, wie du sie tippst)
```

Das erzeugte Salz steht einmal groß im Fenster; zur Kontrolle tippst du es von deiner Notiz ab. Ohne Terminal (automatische
Installation) wird es erzeugt und **nur für root lesbar** unter `/root/n8crosslink-salz.txt` abgelegt – an einen sicheren Ort übertragen
und die Datei löschen. Abschalten: `N8X_DB_ENCRYPT=0 sudo ./install.sh`; Salz aus einer Datei: `N8X_DBSALT_FILE=/pfad/salz.txt`.

### Bestehende Installation: der Assistent

Nach dem Update auf 1.34.0 sehen Admins den Hinweisbalken **„Die Datenbank ist noch nicht verschlüsselt“** (ausblendbar für 7 Tage) und im
Menü ein **!** bei 🛡️ Verschlüsselung.

![Hinweisbalken](screenshots/banner-datenbank.png)

Fehlt SQLCipher noch (z. B. auf einem Raspberry Pi), installiert **🔧 SQLCipher jetzt installieren** es – das ist „Korrigieren“ unter
Berechtigungen & sudo. Danach **🧭 Assistent starten** (nur Superadmins):

| Schritt | |
|---|---|
| 1 · Was passiert | Überblick, Knopf zum Backup |
| 2 · Salz | 🎲 erzeugen (empfohlen) oder ✍️ eigene Phrase; Kopieren oder als Textdatei sichern |
| 3 · Aufschreiben | Salz und **Fingerabdruck** des Schlüssels (z. B. `E7EF-F4F0`); Haken „Ich habe das Salz aufgeschrieben“ |
| 4 · Noch einmal tippen | von der Notiz – Einfügen ist gesperrt; Groß/klein, Leerzeichen und Striche zählen beim erzeugten Salz nicht |
| 5 · Verschlüsseln | mit dem eigenen Superadmin-Passwort bestätigen – der Dienst startet neu und verschlüsselt die Datenbank, **bevor** er sie öffnet |

| ![Salz](screenshots/admin-verschluesselung-salz.png) | ![Aufschreiben](screenshots/admin-verschluesselung-aufschreiben.png) |
|---|---|
| ![Noch einmal tippen](screenshots/admin-verschluesselung-abtippen.png) | ![Bereit](screenshots/admin-verschluesselung-bereit.png) |

Beim Start wird die Datenbank in eine verschlüsselte Kopie exportiert, geprüft (`integrity_check`, Zeilen jeder Tabelle), getauscht; die
unverschlüsselte Datei wird überschrieben und gelöscht. Geht etwas schief, bleibt die Datenbank, wie sie war, und der Grund steht im
Assistenten und im Ereignisprotokoll. FRN, DMR und Zello verbinden sich nach dem Neustart von selbst wieder.

**Neues Salz:** derselbe Assistent mit „🔁 Neues Salz (neuer Schlüssel)“ – SQLCipher-Rekey, das alte Salz gilt danach nicht mehr.

### Auf der Konsole

```bash
sudo /opt/n8crosslink/install.sh --db-encrypt       # verschlüsseln (gleicher Ablauf wie im Installer)
sudo /opt/n8crosslink/install.sh --db-key-recover   # Schlüsseldatei aus dem Salz neu anlegen
sudo /opt/n8crosslink/install.sh --diagnose         # zeigt: Datenbank verschlüsselt? Schlüsseldatei? SQLCipher?
cd /opt/n8crosslink && sudo -u n8crosslink venv/bin/python -m n8crosslink.cli db-status
```

`--check-perms` prüft zusätzlich: `.dbkey` gehört `n8crosslink` und hat 600, SQLCipher ist installiert, und bei verschlüsselter
Datenbank ist die Schlüsseldatei da.

### Schlüsseldatei verloren?

Z. B. nur `crosslink.db` auf einen neuen Rechner kopiert: Der Dienst startet nicht und meldet *„The database is encrypted, but the key
file (.dbkey) is missing – recover it with the salt: sudo /opt/n8crosslink/install.sh --db-key-recover“*. Mit dem Salz legt
`--db-key-recover` die Datei neu an (der Fingerabdruck muss passen) und startet den Dienst. **Ohne Salz und ohne Schlüsseldatei ist die
Datenbank verloren** – dann hilft nur ein Backup.

### Backup und Wiederherstellung

Backups (`.n8xbak`) bleiben, wie sie sind: als Ganzes verschlüsselt mit dem Superadmin-Passwort (AES-256-GCM). Darin liegt die Datenbank
als normale SQLite-Datei – so lässt sich jedes Backup auf **jedem** Rechner einspielen. Beim Einspielen wird sie mit dem Schlüssel
**dieses** Rechners verschlüsselt (siehe [BACKUP.md](BACKUP.md)).

### Zurück auf eine ältere Version?

Versionen vor 1.34.0 können eine verschlüsselte Datenbank nicht öffnen. Wer zurück muss: vorher ein Backup machen, die alte Version neu
installieren und das Backup einspielen.

## 🧩 Was die anderen N8-Systeme dafür brauchen

| System | Stand | Was dort fehlt |
|---|---|---|
| ADN-FRN-Server (N8-Portal) | N8 DB-Crypt seit 2.34, Portal-Feed N8PF1 | nichts für Crosslink. Optional: `n8_dbcrypt.RECOVER` übernehmen (der Befehl in den Meldungen ist dann je System richtig) |
| HBlink4-FreeRadioID | Portal-Feed N8PF1 | **N8 DB-Crypt** noch nicht umgesetzt (gleicher Baustein `n8_dbcrypt.py`) |
| DMR-/FRN-Sprechfunk verschlüsselt | – | geht nur mit einem Tunnel (z. B. WireGuard) zwischen Crosslink und Server; HBP und FRN selbst bleiben unverändert, damit andere Server weiter funktionieren |
