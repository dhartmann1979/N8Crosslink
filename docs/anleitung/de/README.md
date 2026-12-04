# 📘 N8 Crosslink – Schritt für Schritt

<sub>Sprache: **🇩🇪 Deutsch** · [🇬🇧 English](../en/README.md) · [🇫🇷 Français](../fr/README.md) · [🇧🇪 Français (Belgique)](../fr-BE/README.md) · [🇭🇺 Magyar](../hu/README.md) · [🇸🇪 Svenska](../sv/README.md) · [🇳🇱 Nederlands](../nl/README.md) · [🇮🇹 Italiano](../it/README.md) · [🇪🇸 Español](../es/README.md)</sub>

N8 Crosslink verbindet FRN, DMR und Zello zu einem gemeinsamen Funknetz. Diese Anleitung führt durch die ersten Schritte.

> 💡 Die gelben Ziffern im Bild gehören zu den Ziffern im Text.

## Inhalt

1. [Installieren](#1-installieren)
2. [Superadmin anlegen](#2-superadmin-anlegen)
3. [Sprache wählen](#3-sprache-wählen)
4. [FRN verbinden](#4-frn-verbinden)
5. [DMR verbinden](#5-dmr-verbinden)
6. [Routing festlegen](#6-routing-festlegen)
7. [Eigene Domain mit HTTPS](#7-eigene-domain-mit-https)
8. [Aktualisieren](#8-aktualisieren)
9. [Sichern und neu anfangen](#9-sichern-und-neu-anfangen)
10. [Datenbank verschlüsseln](#10-datenbank-verschlüsseln)
11. [Zweiter Raum mit eigener Talkgroup](#11-zweiter-raum-mit-eigener-talkgroup)

## 1. Installieren

Auf einem Debian- oder Ubuntu-Rechner (auch Raspberry Pi) mit sudo-Rechten:

```bash
git clone https://github.com/dhartmann1979/N8Crosslink.git
cd N8Crosslink
sudo ./install.sh
```

Der Installer richtet Programm, Dienst, Vocoder und Rechte unter `/opt/n8crosslink` ein. Danach ist die Oberfläche unter `http://<rechner>:8080` erreichbar.

## 2. Superadmin anlegen

<p align="center"><img src="../img/de/setup.webp" alt="Superadmin anlegen" width="70%"></p>

Beim ersten Aufruf erscheint **Superadmin anlegen** ①: Benutzername und ein Passwort mit mindestens 8 Zeichen, dann wiederholen. Dieses Konto darf alles, auch Sicherungen wiederherstellen. Später meldest du dich im selben Fenster an.

## 3. Sprache wählen

<p align="center"><img src="../img/de/lang.webp" alt="Sprache wählen" width="70%"></p>

Oben rechts öffnet **🌐 DE ▾** ① das Sprachmenü ② mit neun Sprachen. Die Wahl gilt sofort und für alle N8-Oberflächen auf diesem Server. Beim ersten Besuch gilt die Sprache des Browsers.

## 4. FRN verbinden

<p align="center"><img src="../img/de/frn.webp" alt="FRN verbinden" width="100%"></p>

Im Adminbereich unter **1️⃣ Raum 1 · Haupt-TG → 📻 FRN** ① trägst du Server, Port, E-Mail und FRN-Passwort ein ②. Den **Raum** wählst du aus der Liste, die direkt vom FRN-Server gelesen wird. Noch kein FRN-Passwort? Es lässt sich hier beim SystemManager anfordern.

## 5. DMR verbinden

<p align="center"><img src="../img/de/dmr.webp" alt="DMR verbinden" width="100%"></p>

Unter **1️⃣ Raum 1 · Haupt-TG → 📡 DMR** ① stehen DMR-Server, Peer-ID, Passwort und Talkgroups ②. Bei HBlink4-FreeRadioID ist das Passwort dein persönliches FreeRadioID-Passwort – mit der Server-Passphrase ist die Brücke nur Gast und darf nicht in alle Talkgroups senden.

## 6. Routing festlegen

<p align="center"><img src="../img/de/routes.webp" alt="Routing festlegen" width="100%"></p>

Unter **🔀 Routing** ① legst du fest, welche Quelle in welches Netz geht ②, z. B. FRN → DMR und DMR → FRN. Eine Sperrzeit nach dem Senden verhindert Ping-Pong zwischen den Netzen. Änderungen gelten sofort.

## 7. Eigene Domain mit HTTPS

<p align="center"><img src="../img/de/domains.webp" alt="Eigene Domain mit HTTPS" width="100%"></p>

Unter **🌐 Netz, Ports & Domains → 🔒 Domains & HTTPS** ① trägst du eine Domain ein, die per DNS auf den Server zeigt, dazu eine E-Mail-Adresse für Let’s Encrypt ②. Das Zertifikat wird geholt und automatisch erneuert. Ports 80 und 443 müssen aus dem Internet erreichbar sein.

## 8. Aktualisieren

<p align="center"><img src="../img/de/update.webp" alt="Aktualisieren" width="100%"></p>

Unter **🖥️ System → ⬆️ Update** ① siehst du die installierte Version und ob GitHub eine neuere hat ②. **⬆️ Update jetzt installieren** lädt sie, prüft danach die Weboberfläche und stellt bei einem Fehler automatisch die vorherige Version wieder her. Ein Passwort ist dafür nicht nötig.

## 9. Sichern und neu anfangen

<p align="center"><img src="../img/de/backup.webp" alt="Sichern und neu anfangen" width="100%"></p>

Unter **🖥️ System → 💾 Backup & Neuanfang** ① erstellst du eine verschlüsselte Sicherung ② – der Schlüssel ist das Superadmin-Passwort zum Zeitpunkt der Sicherung. Hier lassen sich auch Statistik oder alle Einstellungen zurücksetzen.

## 10. Datenbank verschlüsseln

<p align="center"><img src="../img/de/dbcrypt.webp" alt="Datenbank verschlüsseln" width="100%"></p>

Unter **🖥️ System → 🛡️ Verschlüsselung** ① startet ein Superadmin den Assistenten ②: Salz erzeugen (oder eigene Phrase), aufschreiben, noch einmal abtippen, mit dem Superadmin-Passwort bestätigen. Der Dienst startet neu und verschlüsselt die Datenbank mit SQLCipher (AES-256). **Das Salz wird nirgends gespeichert** – bewahre es sicher auf. Darunter siehst du, wie jede Verbindung zu den anderen N8-Systemen geschützt ist. Neue Installationen fragt der Installer direkt.


## 11. Zweiter Raum mit eigener Talkgroup

<p align="center"><img src="../img/de/room2.webp" alt="Zweiter Raum mit eigener Talkgroup" width="100%"></p>

Unter **2️⃣ Raum 2 · eigene TG** ① koppelst du einen **zweiten FRN-Raum mit eigener FRN-Anmeldung** an eine **zweite DMR-Talkgroup** ② – zusätzlich zur Haupt-TG. Raum 2 bleibt unter sich (nichts geht nach Raum 1 oder Zello); DMR läuft über dieselbe Verbindung, deshalb wartet ein Raum, solange der andere gerade auf DMR spricht.

**Beispiel FRN-Parrot:** In **📻 FRN-Raum 2** ein eigenes FRN-Konto eintragen und den Raum „Parrot“ wählen, in **📡 DMR-Talkgroup 2** z. B. TG **9990** eintragen, Bridge neu starten. Sprich auf TG 9990 – der Parrot spielt dich zurück, und im Dashboard siehst du den ganzen Weg (DMR 2 → FRN 2 → DMR 2) mit Pegel und Spektrum.

---

📖 Ausführliche Beschreibung (Deutsch): [docs/INSTALLATION.md](../../../docs/INSTALLATION.md)
