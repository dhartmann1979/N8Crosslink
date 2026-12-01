# ⚖️ Impressum & Datenschutz

Jede Installation von N8 Crosslink zeigt ein **Impressum** und eine **Datenschutzerklärung** mit den Angaben ihres **Betreibers**:

| Seite | Adresse | Inhalt |
|---|---|---|
| 📄 Impressum | `/impressum` | Name, Anschrift, Kontakt, Verantwortlicher nach § 18 Abs. 2 MStV, Haftungshinweise |
| 🔏 Datenschutz | `/datenschutz` | Verantwortlicher, Server-Protokolle, Cookies, Benutzerkonten, Funkbetrieb und weitere Abschnitte je nach System, Rechte der Betroffenen |

Beide Seiten sind **öffentlich** (auch ohne Anmeldung und ohne JavaScript lesbar) und in der **Fußzeile jeder Seite** verlinkt
(„Impressum · Datenschutz“).

## Pflegen im Adminpanel

**⚙️ Admin → 🎨 Darstellung → ⚖️ Impressum & Datenschutz**

<img src="screenshots/admin-impressum.png" alt="Adminpanel: Impressum & Datenschutz" width="100%">

- **👤 Betreiber & Anschrift**: Name (Pflicht), Verein/Club/Firma, Straße, PLZ und Ort, Land, Rufzeichen.
- **✉️ Kontakt & Verantwortung**: E-Mail (Pflicht), Telefon, Verantwortlicher nach § 18 Abs. 2 MStV (leer = Betreiber),
  Register/USt-IdNr., Hosting-Anbieter. Die E-Mail wird auf Wunsch **verschleiert** angezeigt (`info(at)example.org`).
- **📄 Impressum – Zusatz**: eigener Text unter dem Impressum.
- **🔏 Datenschutzerklärung**: entweder die **Vorlage** (wird aus deinen Angaben und den Funktionen dieses Systems erzeugt,
  mit optionaler Ergänzung) oder ein **eigener Text** – „📋 Vorlage übernehmen“ kopiert die Vorlage zum Anpassen.
- Texte können **Markdown light** enthalten: `# Überschrift`, `- Liste`, `**fett**`, `` `Code` ``, `[Text](https://…)`.
- **💾 Speichern & bestätigen** speichert alles in der SQLite-Datenbank (verschlüsselt, wenn die Datenbank-Verschlüsselung an ist)
  und schreibt einen Eintrag ins Admin-Protokoll. **⟲ Standard** setzt auf die Vorgaben zurück.

## Vorbelegung und Hinweisbalken

Vorbelegt sind die Angaben von **Die N8schicht** (Dennis Prohl · info(at)auf-der-nachtschicht.de). **Wer N8 Crosslink selbst betreibt,
muss hier seine eigenen Angaben eintragen** – rechtlich verantwortlich ist immer der Betreiber der jeweiligen Installation.

Solange die Angaben **nicht bestätigt** sind oder **Pflichtangaben fehlen** (Name, E-Mail, Postanschrift), zeigen Admins nach der
Anmeldung einen **Hinweisbalken** mit „Jetzt prüfen“, und der Menüpunkt trägt ein **!**. Das gilt auch nach einem Update für bestehende
Installationen.

> ℹ️ Nach § 5 DDG bzw. § 18 MStV gehört in der Regel eine **ladungsfähige Postanschrift** (kein Postfach) ins Impressum.
> Die Texte sind eine Vorlage für private, nicht-kommerzielle Funkprojekte und **ersetzen keine Rechtsberatung**.

## 🔗 Vom N8-Portal übernehmen (Standard, seit 1.33.0)

<img src="screenshots/n8-impressum-quelle.png" alt="Quelle der Angaben: vom Portal übernommen" width="100%">

Seit **N8 Legal 1.1** übernimmt N8 Crosslink Impressum und Datenschutz **standardmäßig vom N8-Portal**
(`https://www.auf-der-nachtschicht.de`). Die Angaben werden dann nur noch am Portal gepflegt und sind in allen N8-Systemen gleich.

- **🔗 Vom Portal übernehmen (Standard)** – N8 Crosslink sieht **stündlich** beim Portal nach (und sofort per **🔄 Jetzt abgleichen**).
  Der Abruf ist **bedingt** (`ETag` / `If-None-Match`): Hat sich am Portal nichts geändert, antwortet es mit **304** und es wird
  **nichts übertragen**. Die übernommenen Angaben sind hier nur zum Ansehen (🔒), Ändern geht am Portal.
- **✏️ Eigene Angaben** – wer N8 Crosslink selbst betreibt, wählt das und pflegt seine Angaben wie bisher. Die eigenen Angaben bleiben auch
  gespeichert, solange übernommen wird.
- **Portal** – Adresse der Quelle (nur `https://`). Jedes N8-System kann Quelle sein (`GET /api/legal/export`).
- Die **Datenschutzerklärung** entsteht weiter aus den Funktionen von N8 Crosslink – übernommen werden nur die Angaben des Betreibers.
- Sicherheit: Prüfsumme **SHA-256** über die Angaben; passt sie nicht, wird nichts übernommen. Erkennt ein System sich selbst als Quelle
  (auch über eine Kette), übernimmt es nichts. Ist das Portal nicht erreichbar, bleiben die letzten Angaben stehen.
- Bestehende Installationen mit **eigenen, bestätigten Angaben**, die vom Portal abweichen, behalten sie beim ersten Abgleich
  automatisch („✏️ Eigene Angaben“) – es wird nichts überschrieben.

## Ansicht

<table><tr>
<td width="50%"><img src="screenshots/impressum.png" alt="Impressum"><br><b>📄 Impressum</b> unter <code>/impressum</code></td>
<td width="50%"><img src="screenshots/datenschutz.png" alt="Datenschutz"><br><b>🔏 Datenschutzerklärung</b> unter <code>/datenschutz</code></td>
</tr></table>

## Technik

Gemeinsamer Baustein **N8 Legal 1.1** – gleich in allen N8schicht-Systemen (adn-frn-server, HBlink4-FreeRadioID, N8 Crosslink,
N8-HotSpot, N8-Gateway):

- `n8_legal.py` – Angaben (ein JSON-Wert in der SQLite-Datenbank), Prüfung, Vorlage der Datenschutzerklärung, HTML-Seiten
- `n8-legal.js` – Fußzeilen-Links, Admin-Seite und Hinweisbalken

| Methode | Adresse | Wer |
|---|---|---|
| GET | `/impressum`, `/datenschutz` | alle |
| GET | `/api/legal` | alle (Links für die Fußzeile) |
| GET | `/api/admin/legal` | Admins – Angaben, Hinweise, Vorlage |
| POST | `/api/admin/legal` `{"data": {…}}` | Admins – speichern und bestätigen |
| POST | `/api/admin/legal/reset` | Admins – Vorgaben wiederherstellen |
| GET | `/api/legal/export` | alle – Angaben für andere N8-Systeme, mit `ETag` (unverändert → 304) |
| POST | `/api/admin/legal/source` `{"mode": "portal"\|"local", "url"}` | Admins – Quelle wählen (1.1) |
| POST | `/api/admin/legal/sync` | Admins – jetzt beim Portal abgleichen (1.1) |
