# 🆘 Notzugang vom Portal (seit 1.35.0)

Ein **Admin-Zugang für den Notfall**: Sind die eigenen Konten von N8 Crosslink kaputt, vergessen oder gesperrt, kommt ein Admin trotzdem
hinein – mit dem Notzugang, den das **N8-Portal** (adn-frn-server, 🔐 Admin → 👥 Benutzer & Zugang → 🆘 Notzugang) festlegt und an
alle N8-Systeme verteilt.

<p align="center"><img src="screenshots/notzugang.png" alt="Admin → Benutzer & Zugang → Notzugang" width="90%"></p>

## Voraussetzung

Der Notzugang kommt mit dem **Portal-Feed**. Dafür muss unter ⚙️ Admin → 🏠 Allgemein **📰 Live-Daten für die Portal-Seite** eingeschaltet sein und das System im Portal als Widget mit demselben
Sync-Schlüssel eingetragen sein (📰 Portal → 🧩 Widgets). Mehr ist nicht einzurichten.

## Anmelden

Im normalen Anmeldefenster Namen und Passwort des Notzugangs eintragen. Scheitert die normale Anmeldung und passen Name und Passwort
zum Notzugang, legt N8 Crosslink beim ersten Gebrauch ein Superadmin-Konto mit diesem Namen an (Anzeigename „🆘 Notzugang“, ohne eigenes
nutzbares Passwort) und meldet an. Gibt es schon ein normales Konto mit diesem Namen, wird es entsperrt und zum Superadmin – darum im
Portal einen eigenen Namen wählen. Wo eine gefährliche Aktion das Passwort noch einmal verlangt, gilt das Passwort des Notzugangs.

- **5 falsche Passwörter in 15 Minuten** sperren den Notzugang für 15 Minuten (zusätzlich zur normalen Sperre je Adresse).
- Der Notzugang hat keinen zweiten Faktor. Er ist für den Notfall gedacht – danach im Portal neu festlegen.

## Anzeige und Ablehnen

**Admin → 👥 Benutzer & Zugang → 🆘 Notzugang** zeigt, ob ein Notzugang da ist (Konto, wer ihn wann festgelegt hat, wann er ankam),
ob er gerade gesperrt ist und die letzten Ereignisse (Anmeldung, Sperre, Widerruf). Mit **„Notzugang vom Portal auf diesem System
annehmen“** lässt er sich hier ablehnen; ein vom Notzugang angelegtes Konto wird dann gelöscht. Das Portal sieht das als
„🚫 abgelehnt“.

## Widerruf und Rückmeldung

Widerruft ein Admin den Notzugang im Portal, löscht N8 Crosslink das angelegte Konto samt Sitzungen, sobald der neue Stand ankommt. Jede
Anmeldung mit dem Notzugang meldet N8 Crosslink mit der nächsten Zusammenfassung (mit Push sofort) ans Portal: Dort steht sie im Protokoll
und geht als 🔔 Sicherheits-Mail an alle Admins. Diese Rückmeldung erscheint nie in den öffentlichen Widgets.

## Wie das abgesichert ist

- Es kommt **nur der scrypt-Hash** des Passworts an, nie das Passwort. Gespeichert wird er in der (verschlüsselbaren) Datenbank
  (Schlüssel `n8.emergency` in `meta`).
- Übernommen wird nur ein Stand aus einer **gültigen Anfrage des Portals**: verschlüsselt und signiert mit dem Sync-Schlüssel
  (HMAC-SHA-256), höchstens 5 Minuten alt, nur einmal gültig.
- Jeder Stand trägt eine **Revision**. Nur eine neuere wird übernommen – ein aufgezeichneter alter Stand hebt keinen Widerruf auf.
- Unvernünftige scrypt-Werte (z. B. riesiges N, um das System lahmzulegen) werden abgelehnt.

Gemeinsamer Baustein: **N8 Notzugang 1.0** (`n8_emergency.py`, `n8-emergency.js`) – in allen N8-Repositorys gleich.
