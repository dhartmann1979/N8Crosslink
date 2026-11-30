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

## Ansicht

<table><tr>
<td width="50%"><img src="screenshots/impressum.png" alt="Impressum"><br><b>📄 Impressum</b> unter <code>/impressum</code></td>
<td width="50%"><img src="screenshots/datenschutz.png" alt="Datenschutz"><br><b>🔏 Datenschutzerklärung</b> unter <code>/datenschutz</code></td>
</tr></table>

## Technik

Gemeinsamer Baustein **N8 Legal** – gleich in allen N8schicht-Systemen (adn-frn-server, HBlink4-FreeRadioID, N8 Crosslink,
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
