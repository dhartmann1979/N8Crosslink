"""N8 Legal 1.0 – Impressum und Datenschutzerklärung, gemeinsamer Baustein der N8schicht-Projekte (gleich in allen Repositorys).

Jede N8-Installation zeigt unter /impressum und /datenschutz die Angaben ihres Betreibers. Die Angaben werden im Adminpanel
(🎨 Darstellung → ⚖️ Impressum & Datenschutz) gepflegt und als ein JSON-Wert in der (verschlüsselbaren) SQLite-Datenbank des
Projekts gespeichert. Vorbelegt sind die Angaben von Die N8schicht; wer ein N8-System selbst betreibt, trägt hier seine eigenen ein.
Solange die Angaben nicht im Adminpanel bestätigt wurden oder Pflichtangaben fehlen, zeigt das Adminpanel einen Hinweisbalken.

    legal = N8Legal(load, save, system="N8 Crosslink", features={"accounts", "radio", "zello"})
        load() -> dict | None          gespeicherter JSON-Wert (oder None)
        save(dict) -> None             JSON-Wert speichern
    legal.data()                       alle Angaben (mit Vorgaben aufgefüllt)
    legal.admin_get()                  Angaben + Hinweise + Vorlage für das Adminpanel
    legal.admin_set(d)                 prüfen und speichern (setzt „bestätigt“), wirft LegalError mit Text für den Benutzer
    legal.admin_reset()                zurück auf die Vorgaben (nicht bestätigt)
    legal.warnings()                   Liste der Hinweise für den Hinweisbalken (leer = alles in Ordnung)
    legal.public()                     kurz für die Fußzeile: {"impressum": "/impressum", "datenschutz": "/datenschutz", "operator": …}
    legal.page("impressum" | "datenschutz", css=[…], js=[…], home="/")   vollständige HTML-Seite (serverseitig, ohne JavaScript lesbar)

Features für die Datenschutz-Vorlage: accounts, radio, avatars, aprs, mail, news, zello, stats, client (App ohne Server).
Hängt an keinem Web-Framework.
"""
from __future__ import annotations

import copy
import html
import re
import time
from typing import Any, Callable, Dict, Iterable, List, Optional

VERSION = "1.0.0"

# Vorgaben: Betreiber von Die N8schicht. Andere Betreiber ändern das im Adminpanel.
DEFAULTS: Dict[str, Any] = {
    "name": "Dennis Prohl",          # Name des Betreibers (natürliche Person oder Verein/Firma)
    "org": "",                       # optional: Verein, Club, Firma
    "street": "",                    # ladungsfähige Anschrift
    "zip_city": "",
    "country": "Deutschland",
    "email": "info@auf-der-nachtschicht.de",
    "email_obfuscate": True,         # info(at)domain.de statt info@domain.de anzeigen
    "phone": "",
    "callsign": "",                  # Rufzeichen des Betreibers (optional)
    "responsible": "",               # Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV (leer = Betreiber)
    "register": "",                  # Registereintrag, USt-IdNr. o. Ä. (nur falls vorhanden)
    "extra": "",                     # weiterer Text unter dem Impressum (Markdown light)
    "privacy_mode": "template",      # template = Vorlage aus den Angaben, custom = eigener Text
    "privacy_custom": "",            # eigener Text (Markdown light)
    "privacy_extra": "",             # Ergänzung unter der Vorlage (Markdown light)
    "hoster": "",                    # Hosting-Anbieter (optional, für die Datenschutzerklärung)
    "confirmed": False,              # im Adminpanel geprüft und gespeichert
    "updated": 0,
}

MAX_TEXT = 40000
MAX_LINE = 300


class LegalError(Exception):
    """Text wird dem Benutzer angezeigt."""


# ------------------------------------------------------------------ Markdown light
_LINK = re.compile(r"\[([^\]\n]{1,200})\]\(((?:https?://|mailto:)[^\s)]{1,500})\)")
_BOLD = re.compile(r"\*\*([^*\n]{1,500})\*\*")
_URL = re.compile(r"(?<![\"'=>])\b(https?://[^\s<]{3,300})")


def _inline(text: str) -> str:
    s = html.escape(text, quote=True)
    links: List[str] = []

    def keep(m: "re.Match[str]") -> str:
        links.append(f'<a href="{m.group(2)}" target="_blank" rel="noopener nofollow">{m.group(1)}</a>')
        return f"\x00{len(links) - 1}\x00"

    s = _LINK.sub(keep, s)
    s = _URL.sub(lambda m: (links.append(f'<a href="{m.group(1)}" target="_blank" rel="noopener nofollow">{m.group(1)}</a>')
                            or f"\x00{len(links) - 1}\x00"), s)
    s = _BOLD.sub(r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`\n]{1,200})`", r"<code>\1</code>", s)
    return re.sub("\x00(\\d+)\x00", lambda m: links[int(m.group(1))], s)


def md(text: str) -> str:
    """Markdown light → sicheres HTML: # Überschriften, Absätze, Listen (- / *), **fett**, `Code`, [Text](https://…), Zeilenumbrüche."""
    out: List[str] = []
    para: List[str] = []
    items: List[str] = []

    def flush() -> None:
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            items.clear()

    for raw in str(text or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        h = re.match(r"^(#{1,4})\s+(.*)$", line)
        li = re.match(r"^\s*[-*]\s+(.*)$", line)
        if not line.strip():
            flush()
        elif h:
            flush()
            lvl = min(len(h.group(1)) + 1, 4)
            out.append(f"<h{lvl}>{_inline(h.group(2))}</h{lvl}>")
        elif li:
            if para:
                flush()
            items.append(li.group(1))
        else:
            if items:
                flush()
            para.append(line.strip())
    flush()
    return "\n".join(out)


# ------------------------------------------------------------------ Hauptklasse
class N8Legal:
    def __init__(self, load: Callable[[], Optional[Dict[str, Any]]], save: Callable[[Dict[str, Any]], None], *,
                 system: str = "N8-System", features: Iterable[str] = ("accounts",), brand: str = "Die N8schicht"):
        self._load, self._save = load, save
        self.system, self.brand = system, brand
        self.features = set(features)

    # ---------------------------------------------------------- Daten
    def data(self) -> Dict[str, Any]:
        d = copy.deepcopy(DEFAULTS)
        try:
            stored = self._load() or {}
        except Exception:                                   # noqa: BLE001 – kaputter Wert: Vorgaben zeigen
            stored = {}
        if isinstance(stored, dict):
            for k, v in stored.items():
                if k in DEFAULTS and isinstance(v, type(DEFAULTS[k])):
                    d[k] = v
        return d

    def warnings(self, d: Optional[Dict[str, Any]] = None) -> List[str]:
        d = d or self.data()
        w = []
        if not d["confirmed"]:
            w.append("Impressum und Datenschutzerklärung wurden noch nicht geprüft. Vorbelegt sind die Angaben von "
                     f"{DEFAULTS['name']} ({self.brand}) – wer dieses System selbst betreibt, trägt hier seine eigenen Angaben ein.")
        if not d["name"].strip():
            w.append("Im Impressum fehlt der Name des Betreibers.")
        if not d["email"].strip():
            w.append("Im Impressum fehlt eine E-Mail-Adresse.")
        if not (d["street"].strip() and d["zip_city"].strip()):
            w.append("Im Impressum fehlt die Postanschrift (Straße, PLZ und Ort). Nach § 5 DDG bzw. § 18 MStV ist sie in der Regel Pflicht.")
        if d["privacy_mode"] == "custom" and not d["privacy_custom"].strip():
            w.append("„Eigener Text“ ist für die Datenschutzerklärung gewählt, der Text ist aber leer – angezeigt wird die Vorlage.")
        return w

    def admin_get(self) -> Dict[str, Any]:
        d = self.data()
        return {"data": d, "warnings": self.warnings(d), "defaults": DEFAULTS, "template": self.privacy_markdown(d, True),
                "system": self.system, "features": sorted(self.features), "version": VERSION,
                "urls": {"impressum": "/impressum", "datenschutz": "/datenschutz"}}

    def admin_set(self, new: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(new, dict):
            raise LegalError("Ungültige Angaben.")
        d = self.data()
        for k, default in DEFAULTS.items():
            if k in ("confirmed", "updated") or k not in new:
                continue
            v = new[k]
            if isinstance(default, bool):
                d[k] = bool(v)
            elif k == "privacy_mode":
                if v not in ("template", "custom"):
                    raise LegalError("Unbekannte Art der Datenschutzerklärung.")
                d[k] = v
            else:
                v = str(v if v is not None else "").replace("\r\n", "\n")
                long = k in ("extra", "privacy_custom", "privacy_extra")
                if len(v) > (MAX_TEXT if long else MAX_LINE):
                    raise LegalError(f"„{k}“ ist zu lang.")
                if not long:
                    v = " ".join(v.split())
                d[k] = v.strip() if not long else v.strip("\n")
        if not d["name"].strip():
            raise LegalError("Der Name des Betreibers darf nicht leer sein.")
        if d["email"] and not re.fullmatch(r"[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}", d["email"]):
            raise LegalError("Die E-Mail-Adresse ist ungültig (Beispiel: info@example.org).")
        d["confirmed"], d["updated"] = True, int(time.time())
        self._save(d)
        return self.admin_get()

    def admin_reset(self) -> Dict[str, Any]:
        d = copy.deepcopy(DEFAULTS)
        self._save(d)
        return self.admin_get()

    def public(self) -> Dict[str, Any]:
        d = self.data()
        return {"impressum": "/impressum", "datenschutz": "/datenschutz", "operator": d["org"] or d["name"]}

    # ---------------------------------------------------------- Texte
    def _email(self, d: Dict[str, Any], link: bool) -> str:
        e = d["email"].strip()
        if not e:
            return ""
        if d["email_obfuscate"]:
            return e.replace("@", "(at)")
        return f"[{e}](mailto:{e})" if link else e

    def _address(self, d: Dict[str, Any]) -> List[str]:
        lines = [x for x in (d["org"], d["name"], d["street"], d["zip_city"]) if x.strip()]
        if d["country"].strip() and (d["street"].strip() or d["zip_city"].strip()):
            lines.append(d["country"])
        return lines

    def impressum_markdown(self, d: Optional[Dict[str, Any]] = None) -> str:
        d = d or self.data()
        md_ = ["# Impressum", "", "## Angaben gemäß § 5 DDG", ""] + self._address(d) + [""]
        if d["callsign"].strip():
            md_ += [f"Rufzeichen: {d['callsign']}", ""]
        md_ += ["## Kontakt", ""]
        if d["email"].strip():
            md_.append(f"E-Mail: {self._email(d, True)}")
        if d["phone"].strip():
            md_.append(f"Telefon: {d['phone']}")
        md_.append("")
        if d["register"].strip():
            md_ += ["## Register und Steuern", "", d["register"], ""]
        resp = d["responsible"].strip() or ", ".join(x for x in [d["name"], d["street"], d["zip_city"]] if x.strip())
        md_ += ["## Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV", "", resp, ""]
        md_ += ["## Haftung für Inhalte und Links", "",
                "Die Inhalte dieser Seiten wurden mit Sorgfalt erstellt. Für Richtigkeit, Vollständigkeit und Aktualität wird keine Gewähr "
                "übernommen. Angezeigte Funk- und Teilnehmerdaten (z. B. Rufzeichen, Sprecher, Räume, Positionen) werden automatisch "
                "aus dem laufenden Betrieb übernommen. Für Inhalte externer Links sind ausschließlich deren Betreiber verantwortlich; "
                "bei Bekanntwerden von Rechtsverletzungen werden entsprechende Links umgehend entfernt.", "",
                "## Hinweis", "",
                f"Dieses Angebot ({self.system}) ist ein privates, nicht-kommerzielles Projekt aus dem Bereich Funk und Amateurfunk. "
                "Eine Verbraucherstreitbeilegung vor einer Verbraucherschlichtungsstelle findet nicht statt (§ 36 VSBG).", ""]
        if d["extra"].strip():
            md_ += [d["extra"], ""]
        return "\n".join(md_)

    def privacy_markdown(self, d: Optional[Dict[str, Any]] = None, template_only: bool = False) -> str:
        d = d or self.data()
        if not template_only and d["privacy_mode"] == "custom" and d["privacy_custom"].strip():
            return d["privacy_custom"]
        f = self.features
        contact = ", ".join(self._address(d))
        email = self._email(d, True)
        t = ["# Datenschutzerklärung", "",
             "## 1. Verantwortlicher", "",
             f"Verantwortlich für die Datenverarbeitung auf dieser Website ({self.system}) im Sinne der DSGVO ist:", "",
             contact + (f" – E-Mail: {email}" if email else ""), "",
             "## 2. Grundsätze", "",
             "Personenbezogene Daten werden nur verarbeitet, soweit das für den Betrieb dieses Dienstes nötig ist. Es gibt **keine Werbung, "
             "kein Tracking und keine Analyse-Dienste**, und Daten werden nicht verkauft oder zu Werbezwecken weitergegeben. Schriften und "
             "Programmteile werden vom eigenen Server geladen, nicht von fremden Servern" +
             (" (Ausnahme: Kartenkacheln, siehe APRS-Karte)." if "aprs" in self.features else "."), "",
             "## 3. Server-Protokolle", "",
             "Beim Aufruf der Seiten verarbeitet der Server technisch notwendige Daten: IP-Adresse, Datum und Uhrzeit, aufgerufene Adresse, "
             "Browser-Kennung und Statuscode. Das dient dem sicheren Betrieb (z. B. Abwehr von Angriffen, Sperre nach zu vielen "
             "Fehlversuchen bei der Anmeldung) und der Fehlersuche. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse "
             "am sicheren Betrieb). Protokolle werden nur so lange aufbewahrt, wie es dafür nötig ist, und regelmäßig gelöscht.", "",
             "## 4. Cookies und lokaler Speicher", "",
             "Es werden nur technisch notwendige Cookies und Browser-Speicher verwendet (§ 25 Abs. 2 TDDDG): ein Sitzungs-Cookie nach der "
             "Anmeldung, die gewählte Sprache (`n8_lang`) und Anzeige-Einstellungen wie Theme oder zugeklappte Menüs. Eine Einwilligung "
             "ist dafür nicht erforderlich.", ""]
        n = 5
        if "accounts" in f:
            t += [f"## {n}. Benutzerkonten", "",
                  "Wer ein Konto hat, für den werden Benutzername, Anzeigename, Rolle, ggf. E-Mail-Adresse und Rufzeichen sowie das Passwort "
                  "(nur als sicherer Hash) gespeichert, dazu aktive Sitzungen und ein Protokoll der Anmeldungen und Admin-Aktionen. "
                  "Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO (Nutzung des Dienstes). Die Daten bleiben bis zur Löschung des Kontos "
                  "gespeichert; Protokolleinträge werden regelmäßig bereinigt.", ""]
            n += 1
        if "radio" in f:
            t += [f"## {n}. Funkbetrieb und Live-Anzeige", "",
                  "Dieser Dienst vermittelt Sprechfunk zwischen Teilnehmern. Dabei werden betriebsbedingt Rufzeichen, DMR-ID bzw. "
                  "Stationsname, Sprechgruppe/Raum, Zeitpunkt und Dauer der Durchgänge verarbeitet und **öffentlich im Dashboard angezeigt** "
                  "(„zuletzt gehört“, Statistiken). Im Amateur- und Jedermannfunk sind diese Angaben ihrer Natur nach öffentlich. "
                  "Sprachinhalte werden weitergeleitet, aber nicht dauerhaft aufgezeichnet. Rechtsgrundlage ist Art. 6 Abs. 1 lit. b und f "
                  "DSGVO. Verlauf und Statistiken werden nach den im Adminpanel eingestellten Fristen gelöscht.", ""]
            n += 1
        if "avatars" in f:
            t += [f"## {n}. Profilbilder (FreeRadioID.net)", "",
                  "Profilbilder von Funkteilnehmern werden vom Server bei FreeRadioID.net abgerufen und lokal zwischengespeichert. Dein "
                  "Browser stellt dabei keine Verbindung zu FreeRadioID.net her.", ""]
            n += 1
        if "zello" in f:
            t += [f"## {n}. Zello", "",
                  "Für die Verbindung zu Zello-Kanälen meldet sich der Server bei Zello (Zello Inc., USA) an. Dabei werden Benutzername, "
                  "Kanal und Sprachdaten der Durchgänge über Zello übertragen. Für die Nutzung von Zello gilt dessen eigene "
                  "Datenschutzerklärung.", ""]
            n += 1
        if "aprs" in f:
            t += [f"## {n}. APRS-Karte", "",
                  "Die APRS-Karte zeigt Positionen, Rufzeichen und Meldungen, die von Funkstationen selbst öffentlich ausgesendet und über "
                  "APRS-IS bzw. die DMR-Anbindung empfangen wurden. Die Daten werden höchstens 90 Tage gespeichert. Rechtsgrundlage ist "
                  "Art. 6 Abs. 1 lit. f DSGVO.", "",
                  "Die Kartenkacheln lädt dein Browser direkt von OpenStreetMap (OpenStreetMap Foundation, Großbritannien) bzw. – bei "
                  "der topografischen Karte – von OpenTopoMap; dabei werden deine IP-Adresse und die Browser-Kennung an deren Server "
                  "übertragen. Es gelten deren Datenschutzerklärungen.", ""]
            n += 1
        if "news" in f:
            t += [f"## {n}. News und Portal", "",
                  "Beiträge im Portal werden von den Administratoren verfasst. Für eine einfache Besucherstatistik zählt der Server "
                  "Seitenaufrufe je Domain, Land (aus einer lokalen GeoIP-Datenbank) und Lesedauer – **ohne Cookies und ohne die "
                  "IP-Adresse zu speichern**. Besucher werden nur über einen täglich wechselnden Zufallswert unterschieden und lassen sich "
                  "nicht über mehrere Tage verfolgen. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO.", ""]
            n += 1
        if "mail" in f:
            t += [f"## {n}. E-Mail-Postfächer", "",
                  "Benutzer mit Konto erhalten ein Postfach. Gespeichert werden E-Mails, Kalender, Kontakte und die zugehörigen "
                  "Verbindungsdaten (Absender, Empfänger, Zeit, IP der Gegenstelle), soweit für Zustellung, Spam-Abwehr und Betrieb nötig. "
                  "Inhalte werden nicht ausgewertet. Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO. Wer per E-Mail Kontakt aufnimmt, "
                  "dessen Angaben werden nur zur Bearbeitung der Anfrage verwendet.", ""]
            n += 1
        if "stats" in f:
            t += [f"## {n}. Statistiken", "",
                  "Statistiken über Nutzung und Funkverkehr werden nur zusammengefasst gespeichert und dienen dem Betrieb und der Anzeige im "
                  "Dashboard.", ""]
            n += 1
        if "client" in f:
            t += [f"## {n}. App", "",
                  "Die App speichert Zugangsdaten und Einstellungen nur lokal auf dem Gerät. Sie verbindet sich ausschließlich mit den "
                  "Servern, die du selbst einträgst, und prüft auf GitHub, ob ein Update verfügbar ist. Es werden keine Nutzungsdaten an "
                  "den Entwickler übertragen.", ""]
            n += 1
        t += [f"## {n}. Hosting und Verschlüsselung", "",
              (f"Der Server wird bei {d['hoster']} betrieben. " if d["hoster"].strip() else "") +
              "Die Verbindung zu dieser Website ist mit TLS (HTTPS) verschlüsselt, Zertifikate stammen von Let’s Encrypt. Die Datenbank "
              "des Dienstes kann verschlüsselt gespeichert werden.", ""]
        n += 1
        t += [f"## {n}. Deine Rechte", "",
              "Du hast das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), Einschränkung der Verarbeitung "
              "(Art. 18), Datenübertragbarkeit (Art. 20) und Widerspruch gegen Verarbeitungen auf Grundlage berechtigter Interessen "
              "(Art. 21). Wende dich dazu an die oben genannte Kontaktadresse. Außerdem kannst du dich bei einer "
              "Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO).", ""]
        if d["privacy_extra"].strip() and not template_only:
            t += [d["privacy_extra"], ""]
        t += [f"Stand: {time.strftime('%d.%m.%Y', time.localtime(d['updated'] or time.time()))}"]
        return "\n".join(t)

    # ---------------------------------------------------------- HTML-Seite
    def page(self, kind: str, *, css: Iterable[str] = (), js: Iterable[str] = (), home: str = "/", title: str = "",
             icon: str = "") -> str:
        d = self.data()
        if kind == "impressum":
            body, head = md(self.impressum_markdown(d)), "Impressum"
        else:
            body, head = md(self.privacy_markdown(d)), "Datenschutzerklärung"
        esc = html.escape
        title = title or self.system
        links = "".join(f'<link rel="stylesheet" href="{esc(h)}">' for h in css)
        scripts = "".join(f'<script src="{esc(s)}"></script>' for s in js)
        ico = f'<link rel="icon" href="{esc(icon)}">' if icon else ""
        other = ("/datenschutz", "Datenschutz") if kind == "impressum" else ("/impressum", "Impressum")
        return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(head)} · {esc(title)}</title>{ico}{links}
<style>
/* Rückfall ohne Projekt-CSS; mit dessen body-Regel (Hintergrund, Schrift) gewinnt die des Projekts */
:where(body.n8legal-page){{margin:0;min-height:100vh;font-family:var(--font, system-ui, -apple-system, "Segoe UI", sans-serif);color:var(--text,#e8eaf0);
  background:radial-gradient(1100px 700px at 8% -10%, var(--theme-glow-a, rgba(10,132,255,.35)), transparent 60%),
  radial-gradient(900px 650px at 100% 0%, var(--theme-glow-b, rgba(191,90,242,.28)), transparent 60%),
  radial-gradient(900px 700px at 50% 110%, var(--theme-glow-c, rgba(48,209,88,.18)), transparent 60%),
  linear-gradient(180deg, var(--theme-page-top, #070b17) 0%, var(--theme-page-bottom, #0b1224) 100%);background-attachment:fixed;}}
.n8legal-wrap{{max-width:900px;margin:0 auto;padding:22px 18px 30px;box-sizing:border-box}}
.n8legal-top{{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:16px}}
.n8legal-top a{{color:var(--accent,#5ac8fa);text-decoration:none;font-weight:650}}
.n8legal-top .sp{{flex:1}}
.n8legal-card{{background:var(--glass-bg,rgba(255,255,255,.05));border:1px solid var(--glass-border,rgba(255,255,255,.12));
  border-radius:var(--radius-md,16px);padding:22px 26px;line-height:1.6;backdrop-filter:blur(14px)}}
.n8legal-card h2{{margin:0 0 14px;font-size:1.7em}} .n8legal-card h3{{margin:22px 0 6px;font-size:1.1em;color:var(--accent,#5ac8fa)}}
.n8legal-card h4{{margin:16px 0 4px}} .n8legal-card p,.n8legal-card ul{{margin:6px 0 10px}}
.n8legal-card a{{color:var(--accent,#5ac8fa)}} .n8legal-card code{{font-size:.92em;opacity:.85}}
.n8legal-foot{{text-align:center;margin-top:18px;font-size:12.5px;color:var(--text-dim,#9aa3b2)}}
.n8legal-foot a{{color:var(--text-dim,#9aa3b2)}}
@media (max-width:600px){{.n8legal-card{{padding:16px}}}}
</style>{scripts}</head>
<body class="n8legal-page"><div class="n8legal-wrap">
<div class="n8legal-top"><a href="{esc(home)}">← {esc(title)}</a><span class="sp"></span><a href="{other[0]}">{other[1]}</a></div>
<main class="n8legal-card" translate="no">{body}</main>
<div class="n8legal-foot">© {time.strftime('%Y')} {esc(self.brand)} · <a href="/impressum">Impressum</a> · <a href="/datenschutz">Datenschutz</a></div>
</div></body></html>"""
