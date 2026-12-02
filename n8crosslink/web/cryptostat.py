"""🔐 Verschlüsselung der Verbindungen – Übersicht für Admin → System → 🔐 Verschlüsselung (1.34.0).

Listet jede Verbindung des Crosslinks zu anderen N8-Systemen und zu den Funknetzen mit ihrem Schutz, berechnet aus den
aktuellen Einstellungen. Ändert nichts, liest nur.

Status je Zeile: ``ok`` (verschlüsselt), ``warn`` (sollte verschlüsselt sein, ist es aber nicht – mit Abhilfe),
``proto`` (das Protokoll der Gegenstelle kennt keine Verschlüsselung – nicht änderbar, ohne die Gegenstelle zu brechen),
``local`` (bleibt auf diesem Rechner, verlässt ihn nicht), ``off`` (Verbindung nicht in Gebrauch).
"""
from __future__ import annotations

import ipaddress
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


def _local(host: str) -> bool:
    h = (host or "").strip().strip("[]")
    if h in ("localhost", ""):
        return True
    try:
        a = ipaddress.ip_address(h)
    except ValueError:
        return False
    return a.is_loopback


def _lan(host: str) -> bool:
    try:
        a = ipaddress.ip_address((host or "").strip().strip("[]"))
    except ValueError:
        return False
    return a.is_private or a.is_loopback or a.is_link_local


def _https(url: str) -> bool:
    return urlparse(url or "").scheme == "https"


def row(rid: str, name: str, peer: str, status: str, transport: str, text: str = "", fix: str = "") -> Dict[str, Any]:
    return {"id": rid, "name": name, "peer": peer, "status": status, "transport": transport, "text": text, "fix": fix}


def links(cfg: Dict[str, Any], *, push_url: str = "", legal_url: str = "", legal_on: bool = True,
          sites: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    g, frn, dmr, z, v, ids = (cfg.get(k) or {} for k in ("general", "frn", "dmr", "zello", "vocoder", "ids"))
    out: List[Dict[str, Any]] = []

    # 🌐 Webinterface (Browser, Portal-Abfragen kommen auch hierüber)
    host = str(g.get("web_host") or "0.0.0.0")
    if sites:
        if _local(host):
            out.append(row("web", "🌐 Webinterface", ", ".join(sites), "ok", "HTTPS (nginx, Let's Encrypt) · HSTS",
                           "Der Web-Port antwortet nur auf diesem Rechner – von außen geht es nur über HTTPS."))
        else:
            out.append(row("web", "🌐 Webinterface", ", ".join(sites), "warn", "HTTPS über die Domain · Web-Port zusätzlich unverschlüsselt im Netz",
                           f"Der Web-Port ({g.get('web_port')}) ist im LAN auch ohne HTTPS erreichbar – Anmeldungen gingen dort im Klartext.",
                           "Domains & HTTPS → „🛡️ Nur noch über HTTPS“"))
    else:
        out.append(row("web", "🌐 Webinterface", "Browser", "warn", "HTTP ohne Verschlüsselung",
                       "Noch keine HTTPS-Domain eingerichtet – Anmeldung und Sitzungs-Cookie gehen im Klartext.",
                       "Netz, Ports & Domains → 🔒 Domains & HTTPS"))

    # 📰 Portal-Feed (adn-frn-server) – Abfrage und Push
    if g.get("portal_feed") and len(str(g.get("portal_feed_key") or "")) >= 24:
        t = "Ende-zu-Ende mit dem Sync-Schlüssel (scrypt, SHAKE-256, HMAC-SHA-256), nur einmal gültig, höchstens 5 min alt"
        if push_url and not _https(push_url):
            out.append(row("feed", "📰 Live-Daten fürs N8-Portal", urlparse(push_url).netloc, "ok", t,
                           "Push-Adresse des Portals ist http:// – der Inhalt bleibt trotzdem verschlüsselt und signiert."))
        else:
            out.append(row("feed", "📰 Live-Daten fürs N8-Portal", urlparse(push_url).netloc if push_url else "N8-Portal", "ok",
                           "HTTPS + " + t))
    elif g.get("portal_feed"):
        out.append(row("feed", "📰 Live-Daten fürs N8-Portal", "N8-Portal", "warn", "–",
                       "Eingeschaltet, aber ohne Sync-Schlüssel – das Portal bekommt nichts.", "Allgemein → Sync-Schlüssel eintragen"))
    else:
        out.append(row("feed", "📰 Live-Daten fürs N8-Portal", "N8-Portal", "off", "Ende-zu-Ende mit dem Sync-Schlüssel (wenn eingeschaltet)"))

    # ⚖️ Impressum & Datenschutz, 📰 News-Ticker – vom Portal
    if legal_url:
        peer = urlparse(legal_url).netloc
        st = "ok" if _https(legal_url) else ("ok" if _local(urlparse(legal_url).hostname or "") else "warn")
        tr = "HTTPS, Zertifikat geprüft" if _https(legal_url) else "HTTP (nur auf diesem Rechner erlaubt)"
        out.append(row("legal", "⚖️ Impressum, Datenschutz & 📰 Ticker", peer, st if legal_on else "off", tr,
                       "Öffentliche Texte des Portals – nur über HTTPS angenommen."))

    # 📻 FRN
    if frn.get("enabled"):
        out.append(row("frn-cluster", "📻 FRN Master & Backup erkennen", frn.get("server") or "", "ok" if frn.get("cluster_auto", True) else "off",
                       "HTTPS, Zertifikat geprüft (http nur für Server im eigenen Netz)",
                       "Entscheidet, wohin sich der Crosslink mit dem FRN-Konto anmeldet – deshalb nur verschlüsselt."))
        out.append(row("frn", "📻 FRN-Sprechfunk", f"{frn.get('server')}:{frn.get('port')}", "proto", "FRN-Protokoll (TCP), unverschlüsselt",
                       "FRN kennt keine Verschlüsselung – alle FRN-Clients und -Server sprechen es so. Ändern ginge nur auf beiden Seiten "
                       "(z. B. ein TLS-Tunnel zum ADN-FRN-Server) und bräche die Verbindung zu anderen FRN-Servern."))
    else:
        out.append(row("frn", "📻 FRN-Sprechfunk", "–", "off", "FRN-Protokoll (TCP)"))

    # 📡 DMR
    if dmr.get("enabled"):
        out.append(row("dmr", "📡 DMR (HomeBrew-Protokoll)", f"{dmr.get('host')}:{dmr.get('port')}", "proto",
                       "HBP über UDP, unverschlüsselt · Passwort nur als SHA-256-Antwort, nie im Klartext",
                       "HBlink4/FreeDMR/BrandMeister sprechen HBP nur so. Verschlüsselt ginge es nur mit einem Tunnel "
                       "(z. B. WireGuard) bis zum DMR-Server – dafür braucht es dort eine Gegenstelle."))
    else:
        out.append(row("dmr", "📡 DMR (HomeBrew-Protokoll)", "–", "off", "HBP über UDP"))

    # 💬 Zello
    zs = str(z.get("server") or "")
    if z.get("enabled"):
        ok = zs.startswith("wss://")
        loc = not ok and _local(urlparse(zs).hostname or "")
        out.append(row("zello", "💬 Zello", urlparse(zs).netloc or zs, "ok" if ok else "local" if loc else "warn",
                       "WebSocket über TLS (wss://)" if ok else "WebSocket ohne TLS (ws://)", "",
                       "" if ok or loc else "Zello → WebSocket-Server auf wss:// stellen"))
    else:
        out.append(row("zello", "💬 Zello", "–", "off", "WebSocket über TLS (wss://)"))

    # 🎛️ Vocoder (AMBEserver im Netz)
    if v.get("vocoder_mode") == "ambeserver":
        h = str(v.get("ambeserver_host") or "")
        out.append(row("vocoder", "🎛️ AMBEserver", f"{h}:{v.get('ambeserver_port')}", "local" if _local(h) else "proto",
                       "UDP auf diesem Rechner" if _local(h) else "AMBEserver-Protokoll (UDP), unverschlüsselt",
                       "" if _local(h) else ("Sprachdaten gehen im LAN unverschlüsselt zum AMBEserver – das Protokoll kennt nichts anderes."
                                             if _lan(h) else "Der AMBEserver liegt außerhalb des LAN – Sprachdaten gehen unverschlüsselt durchs Internet."),
                       "" if _local(h) or _lan(h) else "AMBEserver ins LAN holen oder per Tunnel (WireGuard) anbinden"))

    # ⬆️ Updates, 🗂️ ID-Listen
    out.append(row("update", "⬆️ Updates", "github.com", "ok", "HTTPS, Zertifikat geprüft"))
    plain = [k for k in ("subscriber_csv_url", "subscriber_json_url", "local_json_url", "local_csv_url", "user_api_url",
                         "radioid_fallback_url", "talkgroups_url", "avatar_url")
             if ids.get(k) and not _https(str(ids.get(k))) and not _local(urlparse(str(ids.get(k))).hostname or "")]
    out.append(row("ids", "🗂️ ID-Listen & Avatare", "freeradioid.net, github.com", "warn" if plain else "ok",
                   "HTTPS" if not plain else f"{len(plain)} Adresse(n) über http://", "",
                   "ID-Listen & Avatare → Adressen auf https:// stellen" if plain else ""))
    return out
