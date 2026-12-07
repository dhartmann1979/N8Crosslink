"""FastAPI-Webserver: Dashboard, WebSocket-Livedaten, Login und Adminportal."""
from __future__ import annotations

import asyncio
import re
import base64
import glob
import json
import os
import random
import time
from pathlib import Path

from . import n8_security as _sec
from fastapi import Body, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .. import __version__
from .. import backup as bk
from .. import n8_dbcrypt, n8feed

# 🛡️ 1.39: Skripte nur von diesem Server – keine Inline-Skripte und -Handler mehr (static/crosslink.js: data-load/data-err).
# n8_security.py ist in allen N8-Systemen gleich und erlaubt noch 'unsafe-inline'; Crosslink verschärft die Regel hier.
CSP = _sec.CSP.replace("script-src 'self' 'unsafe-inline'", "script-src 'self'")
assert "unsafe-inline" not in CSP.split("style-src")[0]
MAX_BODY = 4 * 1024 * 1024          # 1.39: größte normale Anfrage (vorher 64 MB für alles)
BIG_BODIES = (("/api/admin/restore", 64 * 1024 * 1024),          # Backup einspielen: die ganze Datenbank als base64
              ("/api/admin/vocoder/preview", 12 * 1024 * 1024),  # Vocoder-Vorschau mit WAV (max. 8 MB, base64)
              ("/api/admin/avatars/upload", 8 * 1024 * 1024))    # Zello-Avatar (max. 5 MB, base64)
FEED_MAX = 256 * 1024               # Portal-Feed: eine Anfrage ist wenige KB groß
WS_SEND_TIMEOUT = 5.0               # 1.39: wer 5 s nicht abnimmt (hängendes Handy, schlechtes WLAN), wird getrennt
from ..db import DEFAULT_USER, DEFAULTS, Database

# Meldungen von n8_dbcrypt (in allen N8-Systemen gleich, englisch) -> deutsch für das Adminportal
_DBC_DE = [
    ("An own salt needs at least", "Ein eigenes Salz braucht mindestens 20 Zeichen – oder lass den Assistenten eines erzeugen."),
    ("This salt is too simple", "Dieses Salz ist zu einfach – bitte mehr verschiedene Zeichen verwenden."),
    ("SQLCipher (python package sqlcipher3) is missing", "SQLCipher (Python-Paket sqlcipher3) fehlt – erst „SQLCipher jetzt installieren“ "
                                                         "oder unter Berechtigungen & sudo „Korrigieren“."),
    ("The database is already encrypted with this salt", "Die Datenbank ist bereits mit diesem Salz verschlüsselt."),
]


def _dbc_de(msg: str) -> str:
    return next((de for en, de in _DBC_DE if msg.startswith(en)), msg)

HERE = Path(__file__).parent
COOKIE = "n8x_session"
RANGES = {"today": None, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "90d": 90 * 86400}


def _since(rng: str) -> float:
    if rng == "today" or rng not in RANGES:
        lt = time.localtime()
        return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    return time.time() - RANGES[rng]


NET_LABELS = (("frn", "FRN"), ("dmr", "DMR"), ("zello", "Zello"))


def nets_label(cfg: dict) -> str:
    """Nur die eingeschalteten Netze, z. B. „FRN · DMR“ – für Titel, Untertitel und Fußzeile."""
    on = [lbl for key, lbl in NET_LABELS if (cfg.get(key) or {}).get("enabled")]
    return " · ".join(on) if on else "keine Netze aktiv"


def create_app(bridge) -> FastAPI:  # noqa: ANN001, C901
    db: Database = bridge.db
    # 🔗 links of the N8 network: the portal of the adn-frn-server sends them with every feed request – on top of the link menu
    netlinks = n8feed.NetLinks(os.path.join(os.path.dirname(os.path.abspath(db.path)), "n8net.json"))
    app = FastAPI(title="N8 Crosslink", version=__version__,
                  **{"docs_url": None, "redoc_url": None, "openapi_url": None, **_sec.FASTAPI_KWARGS})

    _dflt = {"t": 0.0, "v": False}

    def default_pw_active() -> bool:
        """Factory login n8schicht/n8schicht still active? (cached – the check is a slow password hash)"""
        if time.time() - _dflt["t"] > 20:
            _dflt.update(t=time.time(), v=db.default_password_active())
        return _dflt["v"]

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):  # noqa: ANN001, ANN202
        path = request.url.path
        if path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            # CSRF: changes only from our own page (custom header + SameSite cookie) – like every N8 system
            if request.headers.get("x-n8") != "1":
                return JSONResponse({"detail": "Missing X-N8 header."}, status_code=403)
            # factory login still active: nothing but setting an own password
            if (path.startswith("/api/admin/") and not path.startswith("/api/admin/users/") and default_pw_active()
                    and db.session_user(request.cookies.get(COOKIE)) == DEFAULT_USER):
                return JSONResponse({"detail": "Bitte zuerst das Standard-Passwort ändern (Admin → Benutzer)."}, status_code=403)
        resp = await call_next(request)
        _sec.headers(resp, https=_sec.is_https(request), csp=CSP)
        return resp

    from ..n8_guard import Guard, LoginGuard
    # 1.39: Anfragen höchstens 4 MB – nur Backup, WAV-Vorschau und Avatar dürfen größer sein
    app.add_middleware(Guard, api_per_min=1200, page_per_min=600, auth_per_min=30, max_body=MAX_BODY, big=BIG_BODIES)
    login_guard = LoginGuard()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]))

    # ------------------------------------------------------------ Auth
    def current_user(request: Request) -> str | None:
        u = db.session_user(request.cookies.get(COOKIE))
        return u or None

    def require_human(request: Request) -> str:      # nur angemeldete Menschen (früher: nicht das Portal) – heute wie require_admin
        return require_admin(request)

    def require_admin(request: Request) -> str:
        u = current_user(request)
        if not u:
            raise HTTPException(401, "Bitte anmelden")
        return u

    def require_superadmin(request: Request, password: str) -> str:
        u = require_admin(request)
        if db.user_role(u) != "superadmin":
            raise HTTPException(403, "Nur für Superadmins")
        if not db.check_login(u, password) and not emergency.confirm(u, password):     # 🆘 auch mit dem Notzugang
            raise HTTPException(401, "Superadmin-Passwort falsch")
        return u

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> str:
        from .public import text as _public_text
        g = bridge.cfg["general"]
        sn = g.get("server_name", "") or ""
        if not db.session_user(request.cookies.get(COOKIE)):
            sn = _public_text(sn)          # ohne Anmeldung keine IPs/Ports, auch nicht im Servernamen
        return env.get_template("index.html").render(title=g.get("title", "N8 Crosslink"), nets=nets_label(db.load_config()),
                                                     server_name=sn, version=__version__,
                                                     theme=_theme(g.get("theme")))

    # ------------------------------------------------------------ N8 Theme 2 (gleiche Farbtechnik wie die anderen N8-Seiten)
    @app.get("/api/theme")
    async def theme_get() -> dict:
        return {"theme": _theme(bridge.cfg["general"].get("theme"))}

    # ------------------------------------------------------------ ⚖️ Impressum & Datenschutz (N8 Legal, gleich in allen N8-Systemen)
    from . import n8_legal as _n8legal
    legal = _n8legal.N8Legal(lambda: json.loads(db.meta_get("n8.legal") or "null"),
                             lambda d: db.meta_set("n8.legal", json.dumps(d, ensure_ascii=False)),
                             system="N8 Crosslink", features={"accounts", "radio", "avatars", "zello", "stats"},
                             # N8 Legal 1.1: Angaben standardmäßig vom N8-Portal übernehmen (abschaltbar mit „Eigene Angaben“)
                             sync_load=lambda: json.loads(db.meta_get("n8.legal.sync") or "null"),
                             sync_save=lambda d: db.meta_set("n8.legal.sync", json.dumps(d, ensure_ascii=False)))
    app.state.legal = legal

    # ------------------------------------------------------------ 🆘 N8 Notzugang 1.0 (gleich in allen N8-Systemen, n8_emergency.py)
    # Admin-Zugang für den Notfall, festgelegt im N8-Portal und mit dem Portal-Feed verteilt (verschlüsselt und signiert mit dem
    # Sync-Schlüssel, nur der Hash). Beim ersten Gebrauch entsteht ein Superadmin-Konto mit seinem Namen; der Widerruf löscht es.
    from . import n8_emergency as _n8em

    def _em_ensure(name: str) -> bool:
        if db.user_role(name):
            db.update_user(name, role="superadmin", disabled=False)
            return False
        import secrets as _secrets
        db.set_user(name, _secrets.token_urlsafe(24), "superadmin")
        db.update_user(name, display_name="🆘 Notzugang")
        return True

    emergency = _n8em.N8Emergency(lambda: json.loads(db.meta_get("n8.emergency") or "null"),
                                  lambda d: db.meta_set("n8.emergency", json.dumps(d, ensure_ascii=False)),
                                  system="N8 Crosslink", ensure_user=_em_ensure, drop_user=db.delete_user,
                                  log=lambda lv, t: db.event("warn" if lv in ("warn", "error") else "info", t))
    app.state.emergency = emergency

    @app.get("/api/admin/emergency")
    async def emergency_get(request: Request) -> dict:
        require_admin(request)
        return emergency.status()

    @app.post("/api/admin/emergency")
    async def emergency_set(request: Request, data: dict = Body(...)) -> dict:
        require_admin(request)
        return await asyncio.to_thread(emergency.set_accept, bool(data.get("accept", True)))
    # 📰 N8 Ticker: Schlagzeilen des Portals (gleiche Adresse wie die Quelle von Impressum & Datenschutz) über diesen Server
    from . import n8_ticker as _n8ticker
    ticker = _n8ticker.N8Ticker(lambda: legal.sync_state().get("url") or _n8legal.DEFAULT_SOURCE)
    app.state.ticker = ticker

    @app.get("/api/n8/ticker")
    async def n8_ticker_get() -> JSONResponse:
        return JSONResponse(await asyncio.to_thread(ticker.get), headers={"Cache-Control": "public, max-age=60"})

    def _legal_page(kind: str) -> HTMLResponse:
        return HTMLResponse(legal.page(kind, css=[f"/static/{x}?v={__version__}" for x in ("crosslink.css", "n8-theme.css", "n8-light.css", "n8-kit.css")],
                                       js=[f"/static/n8-theme.js?v={__version__}"], title=bridge.cfg["general"].get("title", "N8 Crosslink"),
                                       icon="/static/n8crosslink-favicon.svg"), headers={"Cache-Control": "no-cache"})

    @app.get("/impressum", response_class=HTMLResponse)
    async def impressum_page() -> HTMLResponse:
        return _legal_page("impressum")

    @app.get("/datenschutz", response_class=HTMLResponse)
    async def datenschutz_page() -> HTMLResponse:
        return _legal_page("datenschutz")

    @app.get("/api/legal")
    async def legal_public() -> dict:
        return legal.public()

    @app.get("/api/admin/legal")
    async def legal_get(_: str = Depends(require_admin)) -> dict:
        return legal.admin_get()

    @app.post("/api/admin/legal")
    async def legal_set(data: dict = Body(...), u: str = Depends(require_admin)) -> dict:
        try:
            r = legal.admin_set(data.get("data") or {})
        except _n8legal.LegalError as e:
            raise HTTPException(400, str(e))
        bridge.router.event("info", f"Einstellungen: Impressum & Datenschutz gespeichert durch {u}")
        return r

    @app.get("/api/legal/export")
    async def legal_export(request: Request) -> Response:
        """N8 Legal 1.1: Angaben für andere N8-Systeme – mit ETag; unverändert → 304 ohne Inhalt."""
        exp = legal.export()
        tag = legal.etag(exp)
        hdr = {"ETag": tag, "Cache-Control": "no-cache"}
        if tag in [x.strip() for x in (request.headers.get("if-none-match") or "").split(",")]:
            return Response(status_code=304, headers=hdr)
        return Response(json.dumps(exp, ensure_ascii=False), media_type="application/json", headers=hdr)

    @app.post("/api/admin/legal/source")
    async def legal_source(data: dict = Body(...), u: str = Depends(require_admin)) -> dict:
        try:
            r = legal.sync_set(data.get("mode"), data.get("url"))
        except _n8legal.LegalError as e:
            raise HTTPException(400, str(e))
        bridge.router.event("info", "Einstellungen: Impressum & Datenschutz " + (
            "vom Portal übernehmen" if r["sync"]["mode"] == "portal" else "eigene Angaben") + f" ({r['sync']['url']}) durch {u}")
        if r["sync"]["mode"] == "portal":
            res = await asyncio.to_thread(legal.sync)
            r = dict(legal.admin_get(), last=res)
        return r

    @app.post("/api/admin/legal/sync")
    async def legal_sync_now(_: str = Depends(require_admin)) -> dict:
        res = await asyncio.to_thread(legal.sync)
        return dict(legal.admin_get(), last=res)

    async def legal_sync_loop() -> None:
        """Stündlich beim Portal nachsehen – bedingter Abruf, ohne Änderung wird nichts übertragen (304)."""
        await asyncio.sleep(90 + random.randint(0, 240))
        while True:
            try:
                res = await asyncio.to_thread(legal.sync)
                if res.get("result") in ("updated", "kept_local"):
                    bridge.router.event("info", f"Impressum & Datenschutz vom Portal: {res['result']}")
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(3600 + random.randint(0, 300))
    app.state.legal_sync_loop = legal_sync_loop

    @app.post("/api/admin/legal/reset")
    async def legal_reset(u: str = Depends(require_admin)) -> dict:
        r = legal.admin_reset()
        bridge.router.event("info", f"Einstellungen: Impressum & Datenschutz zurückgesetzt durch {u}")
        return r

    @app.post("/api/admin/theme")
    async def theme_save(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        t = _theme(data.get("theme"))
        db.save_section("general", {"theme": t})
        bridge.cfg["general"]["theme"] = t
        return {"ok": True, "theme": t}

    ICONS = HERE / "static" / "icons"
    LONG = {"Cache-Control": "public, max-age=604800"}

    @app.get("/favicon.ico")
    async def favicon() -> Response:
        return Response((ICONS / "favicon.ico").read_bytes(), media_type="image/x-icon", headers=LONG)

    # Logos der verbundenen Systeme (Icon-Set des jeweiligen Servers, siehe neticons.py)
    from ..neticons import NetIcons
    from urllib.parse import urlparse as _urlparse
    _icons = NetIcons(os.path.dirname(os.path.abspath(db.path)))
    _icon_busy: set = set()

    def _icon_host(net: str) -> str:
        c = bridge.cfg
        if net in ("frn", "frn2"):
            p = bridge.router.ports.get(net) if getattr(bridge, "router", None) else None
            t = getattr(p, "target", ("", 0)) if p else ("", 0)
            return (t[0] if t and t[0] else c.get(net, {}).get("server", "")) or ""
        if net in ("dmr", "dmr2"):
            return c.get("dmr", {}).get("host", "") or ""
        if net == "zello":
            try:
                return _urlparse(c.get("zello", {}).get("server", "")).hostname or ""
            except ValueError:
                return ""
        return ""

    @app.get("/api/neticon/{net}")
    async def neticon(net: str) -> Response:
        if net not in ("frn", "dmr", "zello", "frn2", "dmr2"):
            raise HTTPException(404)
        host = _icon_host(net)
        if not host:
            raise HTTPException(404)
        if _icons.due(host) and host not in _icon_busy:
            _icon_busy.add(host)

            async def _bg() -> None:
                try:
                    await asyncio.to_thread(_icons.refresh, host)
                finally:
                    _icon_busy.discard(host)
            asyncio.create_task(_bg())
        c = _icons.cached(host)
        if not c:
            raise HTTPException(404)
        return Response(c[0], media_type=c[1], headers={"Cache-Control": "public, max-age=86400",
                        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})

    @app.get("/apple-touch-icon.png")
    @app.get("/apple-touch-icon-precomposed.png")
    async def apple_icon() -> Response:
        return Response((ICONS / "apple-touch-icon.png").read_bytes(), media_type="image/png", headers=LONG)

    @app.get("/site.webmanifest")
    @app.get("/manifest.json")
    async def manifest() -> Response:
        m = json.loads((ICONS / "site.webmanifest").read_text())
        m["name"] = bridge.cfg["general"].get("title", m["name"])
        return Response(json.dumps(m, ensure_ascii=False), media_type="application/manifest+json")

    @app.get("/api/me")
    async def me(request: Request) -> dict:
        u = current_user(request)
        return {"user": u, "role": db.user_role(u) if u else None, "setup_required": not db.has_users(), "version": __version__,
                "default_password": bool(u) and db.default_password_active()}

    def _client_ip(request: Request) -> str:
        # X-Forwarded-For is only believed from a proxy on this machine (uvicorn forwarded_allow_ips=127.0.0.1)
        return request.client.host if request.client else ""

    @app.post("/api/setup")
    async def setup(request: Request, data: dict = Body(...)) -> JSONResponse:
        if db.has_users():
            raise HTTPException(403, "Superadmin existiert bereits")
        user, pw = str(data.get("username", "")).strip(), str(data.get("password", ""))
        if len(user) < 3 or len(pw) < 8:
            raise HTTPException(400, "Benutzername min. 3, Passwort min. 8 Zeichen")
        db.set_user(user, pw, "superadmin")
        resp = JSONResponse({"ok": True, "user": user})
        resp.set_cookie(COOKIE, db.new_session(user, ip=_client_ip(request), user_agent=request.headers.get("user-agent", "")),
                        httponly=True, samesite="strict", secure=_sec.is_https(request), max_age=12 * 3600)
        return resp

    @app.post("/api/login")
    async def login(request: Request, data: dict = Body(...)) -> JSONResponse:
        user, pw = str(data.get("username", ""))[:64], str(data.get("password", ""))
        ip = _client_ip(request)
        if not login_guard.allowed(ip, user):           # 10 failures per IP / 5 per IP and name in 15 minutes → locked
            raise HTTPException(429, "Zu viele Fehlversuche – bitte 15 Minuten warten")
        await asyncio.sleep(0.3)  # Bremse gegen Durchprobieren
        if not db.check_login(user, pw):
            em_user = await asyncio.to_thread(emergency.login, user, pw, ip)     # 🆘 Notzugang des Portals?
            if not em_user:
                login_guard.failed(ip, user)
                db.event("warn", f"Anmeldung fehlgeschlagen: {user[:40]} ({ip})")
                raise HTTPException(401, "Benutzername oder Passwort falsch")
            user = em_user
        login_guard.ok(ip, user)
        db.event("info", f"Anmeldung: {user} ({_client_ip(request)})")
        resp = JSONResponse({"ok": True, "user": user})
        resp.set_cookie(COOKIE, db.new_session(user, ip=_client_ip(request), user_agent=request.headers.get("user-agent", "")),
                        httponly=True, samesite="strict", secure=_sec.is_https(request), max_age=12 * 3600)
        return resp

    @app.post("/api/logout")
    async def logout(request: Request) -> JSONResponse:
        tok = request.cookies.get(COOKIE)
        if tok:
            db.end_session(tok)
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE)
        return resp

    # ------------------------------------------------------------ öffentliche Daten
    # Ohne Anmeldung keine IPs und Ports (public.scrub); angemeldete Admins sehen alles.
    from . import public

    def sees_all(request: Request) -> bool:
        return bool(db.session_user(request.cookies.get(COOKIE)))

    @app.get("/api/state")
    async def state(request: Request) -> dict:
        snap = bridge.router.snapshot()
        return snap if sees_all(request) else public.scrub(snap)

    @app.get("/api/lastheard")
    async def lastheard(request: Request, limit: int = 50) -> list:
        rows = db.lh_recent(min(max(limit, 1), 500))
        return rows if sees_all(request) else public.scrub(rows)

    @app.get("/api/stats")
    async def stats(range: str = "today") -> dict:  # noqa: A002
        return db.stats(_since(range))

    @app.get("/api/info")
    async def info(request: Request) -> dict:
        g = bridge.cfg["general"]
        cfg = db.load_config()
        sn = g.get("server_name") or ""
        return {"title": g.get("title"), "server_name": sn if sees_all(request) else public.text(sn), "announcement": g.get("announcement"),
                "nets": [k for k, _ in NET_LABELS if (cfg.get(k) or {}).get("enabled")], "nets_label": nets_label(cfg),
                "links": g.get("links", []), "net_links": netlinks.items(n8feed.is_local(request.client.host if request.client else "")),
                "version": __version__, "routes": bridge.cfg["routes"],
                "room2": bool((cfg.get("frn2") or {}).get("enabled") or (cfg.get("dmr2") or {}).get("enabled"))}

    # ------------------------------------------------------------ 📰 Portal-Feed für den adn-frn-server (n8feed.py)
    feed_replay = n8feed.Replay()

    def _nm(call: str, name: str) -> str:
        """„DL1ABC Hans“ → „Hans“ – das Rufzeichen steht im Widget schon davor."""
        n = (name or "").strip()
        return n[len(call):].strip(" ,-") if call and n.upper().startswith(call.upper()) else n

    _st_cache = {"t": 0.0, "v": {}}

    def _today_stats() -> dict:
        """Zahlen von heute – höchstens alle 10 s aus der Datenbank (der Push fragt die Zusammenfassung jede Sekunde)."""
        if time.monotonic() - _st_cache["t"] > 10:
            _st_cache.update(t=time.monotonic(), v=db.stats(_since("today")))
        return _st_cache["v"]

    def feed_summary() -> dict:
        snap = bridge.router.snapshot()
        g = bridge.cfg["general"]
        ports = snap.get("ports") or {}
        on = [p for p in ports.values() if p.get("enabled")]
        up = [p for p in on if p.get("online")]
        a = snap.get("active")
        air = []
        if a:
            t = a.get("talker") or {}
            air.append({"call": t.get("callsign") or "", "name": _nm(t.get("callsign") or "", t.get("name") or ""),
                        "where": f"{t.get('label') or t.get('source', '')}"
                                 + (f" · {t.get('detail')}" if t.get("detail") else "")
                                 + (" → " + ", ".join(str(x).upper() for x in a.get("targets") or []) if a.get("targets") else "")})
        lh = [{"call": r.get("callsign") or r.get("name") or "", "name": _nm(r.get("callsign") or "", r.get("name") or "") if r.get("callsign") else "",
               "where": f"{str(r.get('source') or '').upper()}" + (f" · {r.get('detail')}" if r.get("detail") else ""),
               "ts": r.get("ts_start"), "duration": r.get("duration")}
              for r in public.scrub(db.lh_recent(12)) if r.get("status") != "blocked"][:8]
        st = _today_stats()
        status = "ok" if on and len(up) == len(on) else "warn" if up else "down"
        txt = "" if status == "ok" else "offline: " + ", ".join(p.get("label", "") for p in on if not p.get("online"))
        return n8feed.summary("crosslink", g.get("title") or "N8 Crosslink", __version__, status, txt,
                              [("Networks online", f"{len(up)}/{len(on)}"), ("Talks today", st.get("talks", 0)),
                               ("Airtime today", n8feed.fmt_dur(st.get("airtime", 0))), ("Stations today", st.get("stations", 0))],
                              air, lh)

    _feed_summary_base = feed_summary

    def feed_summary() -> dict:
        """Zusammenfassung + 🆘 Rückmeldung zum Notzugang (das Portal nimmt sie heraus, sie wird nie öffentlich gezeigt)."""
        s = _feed_summary_base()
        rep = emergency.report()
        if rep:
            s["emergency"] = rep
        return s

    def _feed_key() -> str:
        g = db.load_config().get("general") or {}
        return str(g.get("portal_feed_key") or "") if g.get("portal_feed") else ""

    # ⚡ Push: ändert sich etwas, schickt dieses System die Zusammenfassung selbst ans Portal (höchstens 1× je Sekunde, sonst
    # alle 5 min ein Lebenszeichen) – das Portal muss dann nur noch alle 15 min fragen. Ziel und Takt kommen mit jeder Anfrage.
    pusher = n8feed.Pusher(_feed_key, feed_summary, agent=f"N8 Crosslink/{__version__}")
    app.state.feed_pusher = pusher

    def feed_data(d: dict) -> None:
        netlinks.store(d)
        emergency.from_feed(d)                   # 🆘 Notzugang: nur aus einer gültigen (entschlüsselten, signierten) Anfrage
        pusher.note(d)
        if pusher.target:
            pusher.start()                       # der kleine Push-Thread läuft erst, wenn ein Portal fragt

    feed_lock = asyncio.Lock()

    @app.post(n8feed.PATH)
    async def portal_feed(request: Request) -> Response:
        """Live-Zusammenfassung für die Portal-Seite des adn-frn-server – verschlüsselt mit dem Sync-Schlüssel."""
        g = db.load_config().get("general") or {}
        key = str(g.get("portal_feed_key") or "") if g.get("portal_feed") else ""
        try:
            if int(request.headers.get("content-length") or 0) > FEED_MAX:
                return JSONResponse({"detail": "too large"}, status_code=413)
        except ValueError:
            return JSONResponse({"detail": "bad request"}, status_code=400)
        raw = bytearray()
        async for chunk in request.stream():       # 1.39: auch ohne Längenangabe höchstens FEED_MAX lesen
            raw += chunk
            if len(raw) > FEED_MAX:
                return JSONResponse({"detail": "too large"}, status_code=413)
        try:
            async with feed_lock:      # 1.39: eine nach der anderen – jede Anfrage kostet ein scrypt (16 MB), auch eine falsche
                blob = await asyncio.to_thread(n8feed.answer_request, bytes(raw), key, feed_replay, feed_summary, feed_data)
        except n8feed.FeedError as e:
            await asyncio.sleep(1.0)
            return JSONResponse({"detail": str(e)}, status_code=403 if key else 404)
        return Response(blob, media_type=n8feed.CTYPE)

    @app.get("/api/avatar/{source}/{key}")
    async def avatar(source: str, key: str) -> Response:
        source = {"frn2": "frn", "dmr2": "dmr"}.get(source, source)      # Raum 2: dieselben Avatare
        if source not in ("dmr", "frn", "zello"):
            raise HTTPException(404)
        res = await bridge.avatars.get(source, key)
        if not res:
            return Response(status_code=404, headers={"Cache-Control": "public, max-age=3600"})
        mime, data = res
        return Response(data, media_type=mime or "image/png", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/api/events")
    async def public_events(request: Request, limit: int = 20) -> list:
        ev = db.events(min(max(limit, 1), 30))
        return ev if sees_all(request) else public.scrub(ev)

    def _ws_origin(sock: WebSocket) -> str:
        """1.39 – Cross-Site-WebSocket-Hijacking verhindern: der Browser schickt immer Origin – er muss zu Host passen.
        ``"ok"`` = eigene Seite, ``"none"`` = kein Origin (kein Browser, z. B. Werkzeuge im LAN – gilt nur als nicht
        angemeldet), ``"foreign"`` = eine fremde Webseite (wird mit 4403 abgewiesen)."""
        from urllib.parse import urlsplit
        o = sock.headers.get("origin")
        if o is None:
            return "none"
        try:      # nur der Rechnername zählt: hinter nginx fehlt im Host-Kopf der Port ($host)
            a, b = urlsplit(o).hostname, urlsplit("//" + (sock.headers.get("host") or "")).hostname
        except ValueError:
            return "foreign"
        return "ok" if a and a == b else "foreign"

    # 1.39: jede Live-Meldung wird nur EINMAL in JSON verwandelt (je Sicht) – nicht für jeden Browser neu.
    # Alle Warteschlangen bekommen dasselbe dict; der Zwischenspeicher hält es fest, damit id() eindeutig bleibt.
    from collections import OrderedDict
    ws_text: "OrderedDict[int, tuple]" = OrderedDict()

    def ws_encode(msg: dict, full: bool) -> str:
        k = id(msg)
        hit = ws_text.get(k)
        if hit is None or hit[0] is not msg:
            hit = (msg, {})
            ws_text[k] = hit
            while len(ws_text) > 256:
                ws_text.popitem(last=False)
        view = "full" if full or msg.get("type") == "meter" else "public"   # Spektrum: nur Zahlen, ohne Filter
        t = hit[1].get(view)
        if t is None:
            t = hit[1][view] = json.dumps(msg if view == "full" else public.scrub(msg), default=str)
        return t

    @app.websocket("/ws")
    async def ws(sock: WebSocket) -> None:
        # angemeldet? – sonst ohne IPs und Ports. Nach An-/Abmelden baut die Seite die Verbindung neu auf.
        # 1.39: eine fremde Webseite wird abgewiesen (4403); ohne Origin (kein Browser) nur die öffentliche Sicht.
        origin = _ws_origin(sock)
        if origin == "foreign":
            await sock.close(code=4403)
            return
        full = bool(db.session_user(sock.cookies.get(COOKIE))) and origin == "ok"
        view = (lambda m: m) if full else public.scrub
        await sock.accept()
        q: asyncio.Queue = asyncio.Queue()
        bridge.router.listeners.add(q)
        try:
            await asyncio.wait_for(sock.send_text(json.dumps(view(bridge.router.snapshot()), default=str)), WS_SEND_TIMEOUT)
            while True:
                msg = await q.get()
                await asyncio.wait_for(sock.send_text(ws_encode(msg, full)), WS_SEND_TIMEOUT)
        except (WebSocketDisconnect, RuntimeError):
            pass
        except asyncio.TimeoutError:
            try:
                await sock.close(code=1013)
            except Exception:  # noqa: BLE001
                pass
        finally:
            bridge.router.listeners.discard(q)

    @app.websocket("/ws/audio")
    async def ws_audio(sock: WebSocket) -> None:
        """Mithören: 8 kHz / 16 Bit mono PCM der aktiven Durchsage – nur für angemeldete Admins."""
        user = db.session_user(sock.cookies.get(COOKIE))
        origin = _ws_origin(sock)
        if not user or origin != "ok":            # 1.39: nur angemeldet und nur von der eigenen Seite
            await sock.close(code=4403 if origin == "foreign" else 4401)
            return
        await sock.accept()
        q: asyncio.Queue = asyncio.Queue()
        bridge.router.audio_listeners.add(q)
        try:
            a = bridge.router.active
            if a:
                await asyncio.wait_for(sock.send_text(json.dumps({"type": "start", "source": a.source.key, "talker": a.talker.to_dict()})), WS_SEND_TIMEOUT)
            while True:
                item = await q.get()
                if isinstance(item, dict):
                    await asyncio.wait_for(sock.send_text(json.dumps(item)), WS_SEND_TIMEOUT)
                    continue
                chunk = [item]                      # bis zu 3 Rahmen (60 ms) bündeln
                while len(chunk) < 3 and not q.empty() and not isinstance(q._queue[0], dict):  # noqa: SLF001
                    chunk.append(q.get_nowait())
                await asyncio.wait_for(sock.send_bytes(b"".join(chunk)), WS_SEND_TIMEOUT)
                if db.session_user(sock.cookies.get(COOKIE)) is None:
                    break                           # abgemeldet -> Mithören beenden
        except (WebSocketDisconnect, RuntimeError, asyncio.TimeoutError):
            pass
        finally:
            bridge.router.audio_listeners.discard(q)
            try:
                await sock.close()
            except RuntimeError:
                pass

    # ------------------------------------------------------------ Admin
    @app.get("/api/admin/config")
    async def get_config(_: str = Depends(require_admin)) -> dict:
        return {"config": Database.public_config(db.load_config()), "defaults": Database.public_config(DEFAULTS)}

    @app.post("/api/admin/config")
    async def save_config(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        unknown = [s for s in data if s not in DEFAULTS or not isinstance(data[s], dict)]
        if unknown:   # nie still verwerfen – z. B. neue Seite, aber alter Dienst (nach dem Update nicht neu gestartet)
            raise HTTPException(400, f"Unbekannter Bereich {', '.join(map(str, unknown))} – läuft noch eine ältere Version? "
                                     "Dienst neu starten (System → 🧩 Dienste) und noch einmal speichern.")
        for section, values in data.items():
            vals = _coerce(section, values)
            try:
                db.save_section(section, vals)
            except Exception as e:  # noqa: BLE001 – z. B. „attempt to write a readonly database“
                bridge.router.event("error", f"Einstellungen ({section}) nicht gespeichert: {e}")
                raise HTTPException(500, f"Nicht gespeichert – die Datenbank meldet: {e}. "
                                         "System → 🔐 Berechtigungen & sudo → Prüfen/Reparieren.") from e
            bad = await asyncio.to_thread(db.verify_section, section, vals)
            if bad:
                bridge.router.event("error", f"Einstellungen ({section}) nicht in der Datenbank angekommen: {', '.join(bad)}")
                raise HTTPException(500, f"Nicht gespeichert: {', '.join(bad)} fehlt beim Nachlesen aus der Datenbank "
                                         f"({db.path}). Bitte Rechte des Datenordners prüfen (System → 🔐 Berechtigungen & sudo).")
        new = db.load_config()
        # Routing, Texte und Pegel greifen sofort, der Rest nach Neustart
        bridge.cfg["routes"].update(new["routes"])
        # Allgemein wirkt komplett sofort (auch Sprachansage) – nur Web-Adresse/-Port brauchen einen Dienst-Neustart
        bridge.cfg["general"].update({k: v for k, v in new["general"].items() if k not in ("web_host", "web_port")})
        # Klangaufbereitung (AGC, Limiter, FRN-Filter) wirkt sofort
        bridge.cfg.setdefault("audio", {}).update(new.get("audio", {}))
        bridge.router.reload_audio()
        bridge.router.notify()
        restart = any(s in data for s in ("frn", "dmr", "zello", "vocoder", "frn2", "dmr2"))
        return {"ok": True, "restart_required": restart}


    @app.post("/api/admin/restart")
    async def restart(_: str = Depends(require_admin)) -> dict:
        asyncio.create_task(bridge.restart())
        return {"ok": True}

    def _restart_service_soon(why: str = "Neustart aus dem Webinterface") -> None:
        async def _go() -> None:
            await asyncio.sleep(0.5)
            if await bridge.system.sudo_ok():
                ok, _out = await bridge.system.unit_action("n8crosslink.service", "restart")
                if ok:
                    return
            from ..n8_crash import mark_planned
            mark_planned(os.path.dirname(os.path.abspath(db.path)), "n8crosslink.service", why)
            os._exit(3)  # Fallback: systemd startet den Dienst neu (Restart=always)
        asyncio.create_task(_go())

    @app.post("/api/admin/service-restart")
    async def service_restart(_: str = Depends(require_admin)) -> dict:
        _restart_service_soon()
        return {"ok": True}

    # ---- Systemsteuerung (sudo, nur freigegebene Befehle)
    # ---- Domains & HTTPS (Let's Encrypt) – nur angemeldete Admins
    def _resolve(domain: str) -> list[str]:
        import socket
        try:
            return sorted({a[4][0] for a in socket.getaddrinfo(domain, None)})
        except OSError:
            return []

    def _nginx_ports() -> tuple[str, str, str]:
        """Web-Port von N8 Crosslink (aus der Datenbank, auch vor dem Neustart) und die Ports von nginx."""
        c = db.load_config()
        h = c.get("https") or {}
        return (str(int(c["general"].get("web_port") or 8080)), str(int(h.get("http_port") or 80)), str(int(h.get("https_port") or 443)))

    @app.get("/api/admin/domains")
    async def domains_get(_: str = Depends(require_human)) -> dict:
        st = await bridge.system.certs("status", *_nginx_ports(), timeout=60)
        for s_ in st.get("sites") or []:
            s_["dns"] = await asyncio.to_thread(_resolve, s_["domain"])
        st["settings"] = db.load_config().get("https") or {}
        st["web_host"] = bridge.cfg["general"].get("web_host", "0.0.0.0")
        return st

    @app.post("/api/admin/domains")
    async def domains_add(data: dict = Body(...), user: str = Depends(require_human)) -> dict:
        domain = str(data.get("domain") or "").strip().lower().rstrip(".")
        email = str(data.get("email") or "").strip()
        if not re.fullmatch(bridge.system.DOMAIN_RE, domain) or len(domain) > 253:
            raise HTTPException(400, "Domain bitte wie crosslink.example.org angeben")
        if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", email):
            raise HTTPException(400, "Bitte eine gültige E-Mail-Adresse für Let's Encrypt angeben")
        staging = bool(data.get("staging"))
        db.save_section("https", {"email": email, "staging": staging})
        args = ["add", domain, email, *_nginx_ports()] + (["staging"] if staging else [])
        r = await bridge.system.certs(*args, timeout=420)
        r["dns"] = await asyncio.to_thread(_resolve, domain)
        bridge.router.event("info" if r.get("ok") else "warn", f"Domain {domain} von {user}: {r.get('message', '')[:160]}")
        return r

    @app.post("/api/admin/domains/deps")
    async def domains_deps(user: str = Depends(require_human)) -> dict:
        r = await bridge.system.certs("deps", timeout=900)
        bridge.router.event("info" if r.get("ok") else "warn", f"nginx/certbot installieren ({user}): {r.get('message', '')[:160]}")
        return r

    @app.post("/api/admin/domains/{domain}/renew")
    async def domains_renew(domain: str, user: str = Depends(require_human)) -> dict:
        if not re.fullmatch(bridge.system.DOMAIN_RE, domain):
            raise HTTPException(400, "Ungültige Domain")
        r = await bridge.system.certs("renew", domain, timeout=420)
        bridge.router.event("info" if r.get("ok") else "warn", f"Zertifikat {domain} erneuern ({user}): {r.get('message', '')[:160]}")
        return r

    @app.delete("/api/admin/domains/{domain}")
    async def domains_remove(domain: str, user: str = Depends(require_human)) -> dict:
        if not re.fullmatch(bridge.system.DOMAIN_RE, domain):
            raise HTTPException(400, "Ungültige Domain")
        r = await bridge.system.certs("remove", domain, timeout=120)
        bridge.router.event("info" if r.get("ok") else "warn", f"Domain {domain} entfernt ({user}): {r.get('message', '')[:160]}")
        return r

    # ---- 🔌 Ports: alle Ports an einer Stelle (wie „HTTPS & web“ bei HBlink4)
    PORT_KEYS = {  # Abschnitt.Schlüssel -> (kleinster Wert, Neustart: "service" = Dienst, "bridge" = Brücke, "nginx")
        "general.web_port": (1, "service"), "https.http_port": (1, "nginx"), "https.https_port": (1, "nginx"),
        "frn.port": (1, "bridge"), "frn.backup_port": (1, "bridge"), "frn.sysman_port": (1, "bridge"),
        "dmr.port": (1, "bridge"), "dmr.local_port": (0, "bridge"), "vocoder.ambeserver_port": (1, "bridge"),
    }

    @app.get("/api/admin/ports")
    async def ports_get(_: str = Depends(require_human)) -> dict:
        c = db.load_config()
        vals = {k: c[k.split(".")[0]].get(k.split(".")[1]) for k in PORT_KEYS}
        vals["general.web_host"] = c["general"].get("web_host", "0.0.0.0")
        return {"values": vals, "running": {"web_host": bridge.cfg["general"].get("web_host"), "web_port": bridge.cfg["general"].get("web_port")},
                "zello_server": c["zello"].get("server", ""), "frn_server": c["frn"].get("server", ""), "dmr_host": c["dmr"].get("host", ""),
                "vocoder_mode": c["vocoder"].get("vocoder_mode", ""), "ambeserver_host": c["vocoder"].get("ambeserver_host", "")}

    @app.post("/api/admin/ports")
    async def ports_save(data: dict = Body(...), user: str = Depends(require_human)) -> dict:
        import ipaddress
        c = db.load_config()
        changes: dict = {}
        for k, (lo, _) in PORT_KEYS.items():
            if k not in data:
                continue
            try:
                v = int(data[k])
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k}: bitte eine Zahl") from None
            if not lo <= v <= 65535:
                raise HTTPException(400, f"{k}: {lo}–65535")
            sec, key = k.split(".")
            if c[sec].get(key) != v:
                changes[k] = v
        host = str(data.get("general.web_host", c["general"].get("web_host", "0.0.0.0"))).strip()
        try:
            ipaddress.ip_address(host)
        except ValueError:
            raise HTTPException(400, "Web-Adresse: eine IP-Adresse, z. B. 0.0.0.0 (alle), 127.0.0.1 (nur lokal) oder :: (alle, IPv6)") from None
        if host != c["general"].get("web_host", "0.0.0.0"):
            changes["general.web_host"] = host
        merged = {k: changes.get(k, c[k.split(".")[0]].get(k.split(".")[1])) for k in ("general.web_port", "https.http_port", "https.https_port")}
        if len({merged["general.web_port"], merged["https.http_port"], merged["https.https_port"]}) < 3:
            raise HTTPException(400, "Web-Port, HTTP-Port und HTTPS-Port (nginx) müssen verschieden sein")
        if not changes:
            return {"ok": True, "changed": [], "message": "Nichts geändert"}
        by_sec: dict = {}
        for k, v in changes.items():
            sec, key = k.split(".")
            by_sec.setdefault(sec, {})[key] = v
        for sec, vals in by_sec.items():
            db.save_section(sec, vals)
        kinds = {PORT_KEYS.get(k, (0, "service"))[1] for k in changes}
        res = {"ok": True, "changed": sorted(changes), "restart_bridge": "bridge" in kinds, "restart_service": "service" in kinds}
        if kinds & {"nginx", "service"}:      # Domains auf die neuen Ports umschreiben (nur wenn es welche gibt)
            st = await bridge.system.certs("status", *_nginx_ports(), timeout=60)
            if st.get("ok") and st.get("sites"):
                res["nginx"] = await bridge.system.certs("ports", *_nginx_ports(), timeout=180)
        bridge.router.event("info", f"Ports geändert von {user}: " + ", ".join(f"{k}={v}" for k, v in sorted(changes.items()))[:240])
        return res

    @app.post("/api/admin/ports/apply")
    async def ports_apply(user: str = Depends(require_human)) -> dict:
        r = await bridge.system.certs("ports", *_nginx_ports(), timeout=180)
        bridge.router.event("info" if r.get("ok") else "warn", f"nginx-Ports angewandt ({user}): {r.get('message', '')[:160]}")
        return r

    @app.post("/api/admin/domains/local-only")
    async def domains_local_only(data: dict = Body(...), user: str = Depends(require_human)) -> dict:
        """Webinterface nur noch über die HTTPS-Domain (bindet auf 127.0.0.1) – oder wieder an allen Schnittstellen."""
        host = "127.0.0.1" if data.get("on") else "0.0.0.0"
        db.save_section("general", {"web_host": host})
        bridge.cfg["general"]["web_host"] = host
        bridge.router.event("info", f"Web-Adresse auf {host} gestellt von {user} – Dienst startet neu")
        asyncio.get_running_loop().call_later(1.0, lambda: asyncio.ensure_future(bridge.system.unit_action("n8crosslink.service", "restart")))
        return {"ok": True, "web_host": host}

    @app.get("/api/admin/system")
    async def system_status(_: str = Depends(require_admin)) -> dict:
        return await bridge.system.status()

    @app.post("/api/admin/system/unit")
    async def system_unit(data: dict = Body(...), user: str = Depends(require_admin)) -> dict:
        unit, action = str(data.get("unit", "")), str(data.get("action", ""))
        if unit and action in ("start", "stop", "restart"):
            _ka()._hold(unit, action)          # Keep-Alive: von Hand gestoppt bleibt gestoppt
        ok, out = await bridge.system.unit_action(unit, action)
        bridge.router.event("info" if ok else "warn", f"System: {action} {unit} durch {user} – {'ok' if ok else out[:120]}")
        return {"ok": ok, "message": out[:500]}

    # ---- dieselben Adressen wie in allen N8-Systemen (N8 Kit: Admin → System → Dienste, Berechtigungen & sudo, Update-Protokoll)
    @app.get("/api/admin/services")
    async def services_get(_: str = Depends(require_admin)) -> dict:
        st = await bridge.system.status()
        units = [{**u, "actions": [a for a in u.get("actions", []) if st["sudo"]]} for u in st["units"] if not u.get("hidden")]
        return {"ready": st["sudo"], "units": units}

    @app.post("/api/admin/services/{unit}/{action}")
    async def services_action(unit: str, action: str, user: str = Depends(require_admin)) -> dict:
        if action in ("start", "stop", "restart"):
            _ka()._hold(unit, action)
        ok, out = await bridge.system.unit_action(unit, action)
        bridge.router.event("info" if ok else "warn", f"System: {action} {unit} durch {user} – {'ok' if ok else out[:120]}")
        if not ok:
            raise HTTPException(400, out[:300] or "fehlgeschlagen")
        from ..n8_admin import own_unit
        return {"ok": True, "message": out[:500], "self": action in ("restart", "stop") and unit == own_unit()}

    @app.get("/api/admin/perms")
    async def perms_get(_: str = Depends(require_admin)) -> dict:
        st = await bridge.system.status()
        if not (st["sudo"] and st["check_perms"]):
            return {"ok": False, "checks": [], "message": "sudo ist noch nicht eingerichtet – einmal auf der Konsole: sudo /opt/n8crosslink/install.sh --fix-perms"}
        return await bridge.system.check_perms()

    @app.post("/api/admin/perms/fix")
    async def perms_fix(user: str = Depends(require_admin)) -> dict:
        return await system_fix_perms(user)

    @app.get("/api/admin/update-log")
    async def update_log(_: str = Depends(require_admin)) -> dict:
        res = None
        try:
            with open(os.path.join(bridge.updater.data_dir, "update.result"), encoding="utf-8") as f:
                res = json.load(f)
        except (OSError, ValueError):
            pass
        return {"log": bridge.updater.log_tail(200), "result": res, "running": bool(bridge.updater.state.get("running"))}

    @app.post("/api/admin/system/reboot")
    async def system_reboot(user: str = Depends(require_admin)) -> dict:
        bridge.router.event("warn", f"System-Neustart angefordert von {user}")
        ok, out = await bridge.system.reboot()
        return {"ok": ok, "message": out[:300]}

    # ---- Keep-Alive (N8 Admin-Kit, scripts/n8-admin.sh keepalive – jede Minute als root)
    def _ka():
        from ..n8_admin import N8Admin
        return N8Admin(os.path.dirname(os.path.abspath(db.path)))

    @app.get("/api/admin/keepalive")
    async def keepalive_get(_: str = Depends(require_admin)) -> dict:
        return _ka().keepalive()

    @app.post("/api/admin/keepalive")
    async def keepalive_set(data: dict = Body(...), user: str = Depends(require_admin)) -> dict:
        try:
            c = _ka().keepalive_set(data)
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e)) from None
        bridge.router.event("info", f"Keep-Alive geändert von {user}: " + ", ".join(f"{k}={'…' if 'url' in k and v else v}" for k, v in c.items()))
        return _ka().keepalive()

    # ---- Abstürze (N8 Kit 1.3 / n8-admin.sh crash-hook, Keep-Alive, n8_crash.CrashWatch) – gleiche Adressen in allen N8-Systemen
    @app.get("/api/admin/crashes")
    async def crashes_get(_: str = Depends(require_admin)) -> dict:
        return await asyncio.to_thread(_ka().crashes)

    @app.get("/api/admin/crashes/{cid}")
    async def crash_get(cid: str, _: str = Depends(require_admin)) -> dict:
        txt = await asyncio.to_thread(_ka().crash_log, cid)
        if txt is None:
            raise HTTPException(404, "Befund nicht gefunden")
        return {"id": cid, "log": txt}

    @app.post("/api/admin/crashes/ack")
    async def crashes_ack(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        ids = data.get("ids") if isinstance(data.get("ids"), list) else None
        return await asyncio.to_thread(_ka().crash_ack, [str(i) for i in ids or []][:500], bool(data.get("all")))

    @app.post("/api/admin/crashes/delete")
    async def crashes_delete(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        ids = data.get("ids") if isinstance(data.get("ids"), list) else None
        return await asyncio.to_thread(_ka().crash_delete, [str(i) for i in ids or []][:500], bool(data.get("all")))

    @app.get("/api/n8/health")
    async def n8_health(request: Request) -> dict:
        """Für den Keep-Alive: Zustand jedes Netzes – nur direkt von diesem Rechner, nie über einen Proxy."""
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1") or any(h in request.headers for h in ("x-forwarded-for", "x-real-ip", "forwarded", "via")):
            raise HTTPException(403, "local only")
        items = {"web": {"ok": True}}
        for key in ("frn", "dmr", "zello", "frn2", "dmr2"):
            p = bridge.router.ports.get(key)
            if p is None or not p.enabled:
                items[key] = {"ok": True, "off": True}
            else:
                items[key] = {"ok": bool(p.online), "why": "" if p.online else f"{p.label}: {p.state}{' – ' + p.detail if p.detail else ''}"}
        v = bridge.router.vocoder.status() if bridge.router.vocoder else None
        items["vocoder"] = {"ok": not v or v.get("mode") == "none" or bool(v.get("online")),
                            "why": f"Vocoder {v.get('name') if v else ''} nicht bereit"}
        return {"ok": True, "items": items}

    @app.get("/api/admin/system/perms")
    async def system_perms(_: str = Depends(require_admin)) -> dict:
        return await bridge.system.check_perms()

    @app.post("/api/admin/system/fix-perms")
    async def system_fix_perms(user: str = Depends(require_admin)) -> dict:
        ok, out = await bridge.system.fix_perms()
        bridge.router.event("info" if ok else "warn", f"Berechtigungen geprüft und korrigiert durch {user}: {'alles in Ordnung' if ok else 'Fehler bleiben'}")
        res = {"ok": ok, "message": out}
        if bridge.system.config().get("check_perms"):
            res["check"] = await bridge.system.check_perms()
        return res

    # ---- ID-Listen & Avatare
    @app.get("/api/admin/ids")
    async def ids_info(_: str = Depends(require_admin)) -> dict:
        return {"lists": db.idlists_info(), "avatars": db.avatar_stats(),
                "uploads": [r["key"].split(":", 2)[2] for r in db.avatar_list() if r["key"].startswith("upload:zello:")],
                "busy": bridge.idlists.lock.locked(), "avatars_busy": bridge.avatars.lock.locked()}

    @app.post("/api/admin/ids/update")
    async def ids_update(_: str = Depends(require_admin)) -> dict:
        if bridge.idlists.lock.locked():
            return {"ok": False, "message": "Aktualisierung läuft bereits"}
        asyncio.create_task(bridge.idlists.update_all())
        return {"ok": True, "message": "ID-Listen werden geladen …"}

    @app.post("/api/admin/avatars/refresh")
    async def avatars_refresh(_: str = Depends(require_admin)) -> dict:
        if bridge.avatars.lock.locked():
            return {"ok": False, "message": "Aktualisierung läuft bereits"}
        asyncio.create_task(bridge.avatars.refresh_all())
        return {"ok": True, "message": "Avatare werden neu geladen …"}

    @app.post("/api/admin/avatars/upload")
    async def avatar_upload(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        user = str(data.get("username", "")).strip()
        try:
            raw = base64.b64decode(str(data.get("image", "")).split(",")[-1])
        except ValueError:
            raw = b""
        if not user or len(raw) > 5 * 1024 * 1024 or not bridge.avatars.upload("zello", user, raw):
            raise HTTPException(400, "Bitte Zello-Benutzername und ein PNG/JPEG/WebP/GIF (max. 5 MB) angeben")
        return {"ok": True}

    @app.delete("/api/admin/avatars/upload/{user}")
    async def avatar_upload_delete(user: str, _: str = Depends(require_admin)) -> dict:
        db.avatar_delete(f"upload:zello:{user.lower()}")
        return {"ok": True}

    # ---- Backup / Wiederherstellung / Zurücksetzen (nur Superadmin, Passwort erneut)
    @app.post("/api/admin/backup")
    async def make_backup(request: Request, data: dict = Body(...)) -> Response:
        pw = str(data.get("password", ""))
        user = require_superadmin(request, pw)
        data_dir = os.path.dirname(os.path.abspath(db.path))
        name, blob = await asyncio.to_thread(bk.create, db, data_dir, pw, user)
        bridge.router.event("info", f"Verschlüsseltes Backup erstellt von {user} ({len(blob) // 1024} KB)")
        return Response(blob, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    def _blob(data: dict) -> bytes:
        try:
            return base64.b64decode(str(data.get("file", "")).split(",")[-1])
        except ValueError:
            raise HTTPException(400, "Datei unlesbar") from None

    @app.post("/api/admin/restore/inspect")
    async def restore_inspect(request: Request, data: dict = Body(...)) -> dict:
        require_admin(request)
        try:
            manifest, _ = await asyncio.to_thread(bk.inspect, _blob(data), str(data.get("password", "")))
        except bk.BackupError as e:
            raise HTTPException(400, str(e)) from None
        return {"ok": True, "manifest": manifest}

    @app.post("/api/admin/restore")
    async def restore(request: Request, data: dict = Body(...)) -> dict:
        u = require_admin(request)
        if db.user_role(u) != "superadmin":
            raise HTTPException(403, "Nur für Superadmins")
        try:
            manifest, dbbytes = await asyncio.to_thread(bk.inspect, _blob(data), str(data.get("password", "")))
        except bk.BackupError as e:
            raise HTTPException(400, str(e)) from None
        await bridge.stop()
        await asyncio.to_thread(bk.restore_into, db, dbbytes)
        bridge.router.event("info", f"Backup vom {time.strftime('%d.%m.%Y %H:%M', time.localtime(manifest.get('created', 0)))} "
                                    f"(Version {manifest.get('version')}) eingespielt von {u}")
        await bridge.restart()
        return {"ok": True, "manifest": manifest, "relogin": True}

    @app.post("/api/admin/reset")
    async def reset(request: Request, data: dict = Body(...)) -> dict:
        scope = str(data.get("scope", ""))
        if scope not in ("history", "settings", "all"):
            raise HTTPException(400, "Unbekannter Bereich")
        user = require_superadmin(request, str(data.get("password", "")))
        await bridge.stop()
        await asyncio.to_thread(db.reset, scope)
        bridge.router.event("warn", {"history": "Last Heard, Statistik und Ereignisse gelöscht",
                                     "settings": "Alle Einstellungen auf Standard zurückgesetzt",
                                     "all": "Komplett zurückgesetzt (Standard-Login n8schicht/n8schicht)"}[scope] + f" von {user}")
        await bridge.restart()
        return {"ok": True, "relogin": scope == "all"}

    # ---- 🔐 Verschlüsselung: Datenbank (N8 DB-Crypt, SQLCipher) und Übersicht der Verbindungen
    DBC_APP = "n8crosslink"                      # gleiches Salz in allen N8-Systemen -> trotzdem eigener Schlüssel je System

    def _dbc_status() -> dict:
        data_dir = os.path.dirname(os.path.abspath(db.path))
        st = n8_dbcrypt.status(data_dir, os.path.basename(db.path))
        try:
            until = float(db.meta_get("dbcrypt.banner_until") or 0)
        except (TypeError, ValueError):
            until = 0.0
        st["banner"] = bool(not st["encrypted"] and not st["pending"] and time.time() >= until)
        st["banner_until"] = until
        st["db_size"] = sum(os.path.getsize(os.path.join(data_dir, f)) for f in os.listdir(data_dir)
                            if f.startswith(os.path.basename(db.path)) and os.path.isfile(os.path.join(data_dir, f)))
        st["key_path"] = st["key_path"].replace(data_dir, "data") if st.get("key_path") else ""
        st["recover"] = n8_dbcrypt.RECOVER
        return st

    @app.get("/api/admin/dbcrypt")
    async def dbcrypt_status(_: str = Depends(require_admin)) -> dict:
        return await asyncio.to_thread(_dbc_status)

    @app.get("/api/admin/crypto")
    async def crypto_overview(_: str = Depends(require_admin)) -> dict:
        """Alles auf einen Blick: Datenbank + jede Verbindung mit ihrem Schutz."""
        from . import cryptostat
        sites: list = []
        try:
            st = await bridge.system.certs("status", *_nginx_ports(), timeout=30)
            sites = [x["domain"] for x in st.get("sites") or [] if x.get("enabled") and not x.get("legacy")]
        except Exception:  # noqa: BLE001 – ohne sudo/nginx einfach ohne Domains
            pass
        ls = legal.sync_state()
        push = (getattr(app.state, "feed_pusher", None).target or {}).get("url", "") if getattr(app.state, "feed_pusher", None) else ""
        rows = cryptostat.links(db.load_config(), push_url=push, legal_url=str(ls.get("url") or _n8legal.DEFAULT_SOURCE),
                                sites=sites)
        return {"db": await asyncio.to_thread(_dbc_status), "links": rows}

    @app.post("/api/admin/dbcrypt/salt")
    async def dbcrypt_salt(request: Request) -> dict:
        u = require_admin(request)
        if db.user_role(u) != "superadmin":
            raise HTTPException(403, "Nur für Superadmins")
        return {"salt": n8_dbcrypt.new_salt()}           # einmal im Assistenten gezeigt, nirgends gespeichert

    @app.post("/api/admin/dbcrypt/check")
    async def dbcrypt_check(request: Request, data: dict = Body(...)) -> dict:
        u = require_admin(request)
        if db.user_role(u) != "superadmin":
            raise HTTPException(403, "Nur für Superadmins")
        try:
            salt = n8_dbcrypt.check_salt(str(data.get("salt") or ""))
        except n8_dbcrypt.CryptError as e:
            raise HTTPException(400, _dbc_de(str(e))) from None
        key = await asyncio.to_thread(n8_dbcrypt.derive, salt, DBC_APP)
        return {"ok": True, "kind": n8_dbcrypt.kind_of(salt), "salt": salt, "fingerprint": n8_dbcrypt.fingerprint(key)}

    @app.post("/api/admin/dbcrypt/start")
    async def dbcrypt_start(request: Request, data: dict = Body(...)) -> dict:
        """Letzter Schritt des Assistenten: Salz noch einmal getippt + Superadmin-Passwort – dann startet der Dienst neu und
        verschlüsselt die Datenbank, bevor er sie öffnet."""
        u = require_superadmin(request, str(data.get("password", "")))
        salt, again = str(data.get("salt") or ""), str(data.get("confirm") or "")
        if n8_dbcrypt.normalize(salt) != n8_dbcrypt.normalize(again):
            raise HTTPException(400, "Das noch einmal getippte Salz passt nicht – bitte mit der Notiz vergleichen.")
        data_dir = os.path.dirname(os.path.abspath(db.path))
        try:
            job = await asyncio.to_thread(n8_dbcrypt.prepare, data_dir, salt, DBC_APP, u)
        except n8_dbcrypt.CryptError as e:
            raise HTTPException(400, _dbc_de(str(e))) from None
        bridge.router.event("info", f"🔐 Datenbank {'verschlüsseln' if job['mode'] == 'encrypt' else 'neuer Schlüssel'} gestartet von {u} "
                                    f"(Fingerabdruck {job['fingerprint']}) – Dienst startet neu")
        _restart_service_soon("Datenbank verschlüsseln")
        return {"ok": True, **job}

    @app.post("/api/admin/dbcrypt/later")
    async def dbcrypt_later(user: str = Depends(require_admin)) -> dict:
        db.meta_set("dbcrypt.banner_until", str(time.time() + 7 * 86400))
        return {"ok": True}

    # ---- FRN: öffentliches Fehlerprotokoll von freeradionetwork.de (Grund für abgelehnte Anmeldungen)
    @app.get("/api/admin/frn/rooms")
    async def frn_rooms(server: str = "", port: int = 0, room: int = 1, _: str = Depends(require_admin)) -> dict:
        """Räume des FRN-Servers für das Auswahlmenü (live, Dashboard oder kurze Anmeldung) – ``room=2`` für Raum 2."""
        from .. import frn_rooms
        sec = "frn2" if room == 2 else "frn"
        s = db.load_config()[sec]
        host = (server or s.get("server") or "").strip()
        if len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9.\-]+", host or "-"):
            raise HTTPException(400, "Ungültiger Servername")
        fp = bridge.router.ports.get(sec)
        main = bridge.router.ports.get("frn")
        if sec == "frn2" and not getattr(fp, "online", False) and getattr(main, "online", False) and getattr(main, "nets", None) \
                and str(getattr(main, "target", ("",))[0]).lower() == host.lower():
            fp = main                          # Raum 2 noch offline: Raumliste aus der Verbindung von Raum 1 (gleicher Server)
        return await frn_rooms.rooms(host, int(port or s.get("port") or 10024), s, fp)

    @app.get("/api/admin/frn/errorlog")
    async def frn_errorlog(force: bool = False, _: str = Depends(require_admin)) -> dict:
        from .. import frn_errorlog as el
        c = db.load_config()
        s = c["frn"]
        cs, hosts = [s.get("callsign", "")], [s.get("server", ""), s.get("backup_server", "")]
        s2 = c.get("frn2") or {}
        if s2.get("enabled"):                  # Raum 2: zweites Konto und Server mit abfragen
            cs += [s2.get("callsign", "")]
            hosts += [s2.get("server", ""), s2.get("backup_server", "")]
        cs, hosts = list(dict.fromkeys(cs)), list(dict.fromkeys(hosts))
        entries, err = await el.fetch(force=force)
        mine = el.relevant(entries, cs, hosts)
        seen = {(e["ts"], e["kind"], e["id"]) for e in mine}
        return {"ok": not err, "error": err, "page": el.PAGE, "fetched": el._cache["t"], "total": len(entries),
                "span": [entries[0]["ts"], entries[-1]["ts"]] if entries else None,
                "scope": {"callsigns": [c for c in cs if c], "servers": [h for h in hosts if h]},
                "mine": el.summarize(mine), "others": el.summarize([e for e in entries if (e["ts"], e["kind"], e["id"]) not in seen])[:15]}

    # ---- FRN: Passwort anfordern (Registrierung beim System Manager)
    last_frn_req = {"t": 0.0}

    @app.post("/api/admin/frn/request-password")
    async def frn_request_password(data: dict = Body(...), user: str = Depends(require_admin)) -> dict:
        from ..frn import request_password
        if time.time() - last_frn_req["t"] < 60:
            return {"ok": False, "title": "Bitte warten",
                    "message": f"Eine Anforderung ist erst vor {int(time.time() - last_frn_req['t'])} s gelaufen – bitte eine Minute warten."}
        v = dict(db.load_config()["frn2" if str(data.get("room")) == "2" else "frn"])
        v.update({k: str(val) for k, val in data.items() if k in v and val not in (None, "")})
        last_frn_req["t"] = time.time()
        ok, title, msg = await request_password(v)
        bridge.router.event("info" if ok else "warn", f"FRN-Passwort angefordert von {user} für {v.get('callsign')}: {title}")
        return {"ok": ok, "title": title, "message": msg}

    @app.post("/api/admin/announce/preview")
    async def announce_preview(data: dict = Body(...), _: str = Depends(require_admin)) -> Response:
        from .. import announce
        if not announce.available():
            raise HTTPException(503, "espeak-ng ist nicht installiert – sudo /opt/n8crosslink/update.sh ausführen")
        cfg = dict(bridge.cfg["general"])
        cfg.update({k: v for k, v in data.items() if k.startswith("announce_") and v not in (None, "")})
        cs = str(data.get("callsign") or "DO1TEST")[:20]
        text = announce.speech_text(cs, cs, cfg)
        pcm = await asyncio.get_running_loop().run_in_executor(None, announce.synth, text, cfg)
        if not pcm:
            raise HTTPException(500, "Ansage konnte nicht erzeugt werden")
        import io as _io
        import wave as _wave
        buf = _io.BytesIO()
        with _wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(pcm)  # noqa: E702
        return Response(buf.getvalue(), media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # ---- N8schicht-Vocoder: Klang-Einstellungen (live) und Probehören
    @app.get("/api/admin/vocoder/params")
    async def vocoder_params(_: str = Depends(require_admin)) -> dict:
        from ..vocoder import PROFILES, effective_options, params_for_ui
        c = db.load_config()["vocoder"]
        v = bridge.vocoder
        return {"mode": c.get("vocoder_mode"), "profile": c.get("n8vocoder_profile", "n8schicht"),
                "profiles": list(PROFILES), "params": params_for_ui(c), "effective": effective_options(c),
                "active": bool(v and v.mode == "n8vocoder" and v.online),
                "bad": getattr(getattr(v, "codec", None), "bad_options", [])}

    @app.post("/api/admin/vocoder/options")
    async def vocoder_options(data: dict = Body(...), user: str = Depends(require_admin)) -> dict:
        from ..vocoder import PROFILES, effective_options
        prof = str(data.get("profile") or "n8schicht")
        if prof not in PROFILES:
            raise HTTPException(400, "Unbekanntes Profil")
        own = data.get("options") or {}
        own = {side: {str(k): float(val) for k, val in (own.get(side) or {}).items()} for side in ("enc", "dec", "post", "pre")}
        db.save_section("vocoder", {"n8vocoder_profile": prof, "n8vocoder_options": own})
        bridge.cfg["vocoder"].update({"n8vocoder_profile": prof, "n8vocoder_options": own})
        eff = effective_options(bridge.cfg["vocoder"])
        v = bridge.vocoder
        bad = await v.set_options(eff) if v and v.mode == "n8vocoder" else []
        if v and v.mode != "n8vocoder":
            v._set_post(eff)          # Mitten/Höhen vor dem Encoder wirken auch mit USB-Stick/AMBEserver
        bridge.router.event("info", f"Vocoder-Klang geändert von {user} (Profil {prof})")
        return {"ok": not bad, "bad": bad, "live": bool(v and v.mode == "n8vocoder"), "effective": eff}

    @app.post("/api/admin/vocoder/preview")
    async def vocoder_preview(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        from .. import preview
        try:
            return await preview.run(data, bridge.cfg["vocoder"])
        except preview.PreviewError as e:
            raise HTTPException(400, str(e)) from e

    # ---- Software-Vocoder
    @app.post("/api/admin/vocoder/build")
    async def vocoder_build(user: str = Depends(require_admin)) -> dict:
        ok, out = await bridge.system.build_vocoder()
        bridge.router.event("info" if ok else "warn", f"N8schicht-Vocoder gebaut durch {user}: {'ok' if ok else 'Fehler'}")
        return {"ok": ok, "message": out}

    # ---- Updates
    @app.get("/api/admin/update")
    async def update_state(_: str = Depends(require_admin)) -> dict:
        res = None
        try:
            with open(os.path.join(bridge.updater.data_dir, "update.result"), encoding="utf-8") as f:
                res = json.load(f)
        except (OSError, ValueError):
            pass
        return {**bridge.updater.state, "systemd": bridge.updater.systemd_ready() or await bridge.system.sudo_ok(),
                "log": bridge.updater.log_tail(), "result": res}

    @app.post("/api/admin/update/check")
    async def update_check(_: str = Depends(require_admin)) -> dict:
        return await bridge.updater.check()

    @app.post("/api/admin/update/now")
    async def update_now(user: str = Depends(require_admin)) -> dict:
        return await bridge.updater.request_update(user, bridge.system)

    @app.post("/api/admin/vocoder-test")
    async def vocoder_test(_: str = Depends(require_admin)) -> dict:
        v = bridge.vocoder
        if v is None or not v.running:
            return {"ok": False, "message": "Vocoder ist nicht gestartet (DMR deaktiviert?)"}
        from ..vocoder import tone_test
        r = await tone_test(v)
        msg = (f"1-kHz-Ton über {r['frames']} Rahmen: {r['ms']} ms je Rahmen, Ergebnis {r['hz']} Hz"
               if r["frames"] else "Keine Antwort vom Vocoder")
        return {"ok": r["ok"], "ms": r["ms"], "status": v.status(), "message": msg}

    @app.get("/api/admin/serial-ports")
    async def serial_ports(_: str = Depends(require_admin)) -> list:
        ports = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*") + glob.glob("/dev/serial/by-id/*"))
        return ports

    @app.get("/api/admin/events")
    async def events(limit: int = 200, _: str = Depends(require_admin)) -> list:
        return db.events(min(limit, 1000))

    # ---- 👥 Benutzer & Zugang – wie HBlink4-FreeRadioID (N8 Kit: N8Kit.access.view, gleiche Adressen in allen N8-Systemen)
    ROLES = ("superadmin", "admin")

    def _user_row(u: dict) -> dict:
        return {"id": u["username"], "username": u["username"], "display_name": u.get("display_name") or "", "role": u["role"],
                "disabled": bool(u.get("disabled")), "last_login": u.get("last_login"), "created": u.get("created")}

    def _may_manage(me_: str, target_role: str) -> None:
        if target_role == "superadmin" and db.user_role(me_) != "superadmin":
            raise HTTPException(403, "Nur ein Superadmin darf Superadmins ändern")

    @app.get("/api/admin/users")
    async def users(_: str = Depends(require_admin)) -> dict:
        return {"users": [_user_row(u) for u in db.list_users()]}

    @app.post("/api/admin/users")
    async def add_user(data: dict = Body(...), me_: str = Depends(require_admin)) -> dict:
        user, pw = str(data.get("username", "")).strip(), str(data.get("password", ""))
        role = str(data.get("role") or "admin")
        if len(user) < 3 or len(pw) < 8:
            raise HTTPException(400, "Benutzername min. 3, Passwort min. 8 Zeichen")
        if role not in ROLES:
            raise HTTPException(400, "Unbekannte Rolle")
        if db.user_role(user):
            raise HTTPException(400, "Den Benutzer gibt es schon")
        _may_manage(me_, role)
        db.set_user(user, pw, role)
        db.update_user(user, display_name=str(data.get("display_name") or ""))
        bridge.router.event("info", f"Benutzer {user} angelegt durch {me_}")
        return {"ok": True}

    @app.patch("/api/admin/users/{name}")
    async def edit_user(name: str, request: Request, data: dict = Body(...), me_: str = Depends(require_admin)) -> dict:
        cur = db.user_role(name)
        if not cur:
            raise HTTPException(404, "Benutzer nicht gefunden")
        if name == me_:
            return await _edit_self(name, request, data)
        _may_manage(me_, cur)
        role = data.get("role")
        if role is not None:
            if role not in ROLES:
                raise HTTPException(400, "Unbekannte Rolle")
            _may_manage(me_, role)
            if name == me_ and role != cur:
                raise HTTPException(400, "Die eigene Rolle lässt sich nicht ändern")
        if data.get("disabled") and name == me_:
            raise HTTPException(400, "Das eigene Konto lässt sich nicht sperren")
        pw = str(data.get("password") or "")
        if pw and len(pw) < 8:
            raise HTTPException(400, "Passwort min. 8 Zeichen")
        db.update_user(name, display_name=data.get("display_name"), role=role,
                       disabled=None if "disabled" not in data else bool(data.get("disabled")), password=pw or None)
        _dflt["t"] = 0.0
        bridge.router.event("info", f"Benutzer {name} geändert durch {me_}")
        return {"ok": True}

    async def _edit_self(name: str, request: Request, data: dict) -> dict:
        """Eigenes Konto (auch als Superadmin): Anzeigename und Passwort – nur mit dem aktuellen Passwort.
        Rolle, Sperre und Löschen gibt es für das eigene Konto nicht."""
        if data.get("role") not in (None, "", db.user_role(name)) or data.get("disabled"):
            raise HTTPException(400, "Die eigene Rolle und Sperre lassen sich nicht ändern")
        pw = str(data.get("password") or "")
        if pw:
            if len(pw) < 8:
                raise HTTPException(400, "Passwort min. 8 Zeichen")
            if "password2" in data and str(data.get("password2") or "") != pw:
                raise HTTPException(400, "Die beiden neuen Passwörter stimmen nicht überein")
            ok = await asyncio.to_thread(db.verify_user, name, str(data.get("current_password") or ""))
            if not ok:
                await asyncio.sleep(1.0)                 # Raten bremsen
                raise HTTPException(403, "Aktuelles Passwort ist falsch")
            if pw == str(data.get("current_password") or ""):
                raise HTTPException(400, "Das neue Passwort ist dasselbe wie das alte")
        db.update_user(name, display_name=data.get("display_name"), password=pw or None)
        ended = db.end_other_sessions(name, request.cookies.get(COOKIE)) if pw else 0
        _dflt["t"] = 0.0
        if pw:
            bridge.router.event("info", f"Benutzer {name} hat das eigene Passwort geändert"
                                        + (f" – {ended} andere Anmeldung(en) beendet" if ended else ""))
        else:
            bridge.router.event("info", f"Benutzer {name} hat das eigene Konto geändert")
        return {"ok": True, "password_changed": bool(pw), "sessions_ended": ended}

    @app.delete("/api/admin/users/{name}")
    async def del_user(name: str, me_: str = Depends(require_admin)) -> dict:
        if name == me_:
            raise HTTPException(400, "Eigenes Konto kann nicht gelöscht werden")
        cur = db.user_role(name)
        if cur:
            _may_manage(me_, cur)
            if cur == "superadmin" and sum(1 for u in db.list_users() if u["role"] == "superadmin") <= 1:
                raise HTTPException(400, "Der letzte Superadmin kann nicht gelöscht werden")
        db.delete_user(name)
        bridge.router.event("info", f"Benutzer {name} gelöscht durch {me_}")
        return {"ok": True}

    @app.get("/api/admin/audit")
    async def audit_get(_: str = Depends(require_admin)) -> dict:
        """📜 Protokoll: Anmeldungen und Änderungen im Adminbereich (aus den Ereignissen der Bridge)."""
        import re as _re
        rx = _re.compile(r"^(Anmeldung|Benutzer |Sitzung |System: |Einstellungen|Backup|Wiederherstell|Zurückgesetzt|Update)")
        out = []
        for e in db.events(1000):
            if rx.match(e["text"]):
                m = _re.search(r"durch (\S+)", e["text"]) or _re.search(r"Anmeldung(?: fehlgeschlagen)?: (\S+)", e["text"])
                ip = _re.search(r"\(([0-9a-fA-F:.]+)\)$", e["text"])
                out.append({"ts": e["ts"], "action": e["text"].split(":")[0].split(" ")[0], "username": m.group(1) if m else "",
                            "detail": e["text"], "ip": ip.group(1) if ip else ""})
            if len(out) >= 200:
                break
        return {"audit": out}

    @app.get("/api/admin/sessions")
    async def sessions_get(request: Request, _: str = Depends(require_admin)) -> dict:
        mine = Database.session_id(request.cookies.get(COOKIE) or "")
        return {"sessions": [{**{k: v for k, v in x.items() if k != "_token"}, "current": x["id"] == mine} for x in db.list_sessions()]}

    @app.delete("/api/admin/sessions/{sid}")
    async def sessions_revoke(sid: str, me_: str = Depends(require_admin)) -> dict:
        if not db.revoke_session(sid):
            raise HTTPException(404, "Sitzung nicht gefunden")
        bridge.router.event("info", f"Sitzung {sid} beendet durch {me_}")
        return {"ok": True}

    @app.get("/api/admin/export")
    async def export(_: str = Depends(require_admin)) -> Response:
        cfg = Database.public_config(db.load_config())
        return Response(json.dumps(cfg, indent=2, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": "attachment; filename=n8crosslink-config.json"})

    @app.post("/api/admin/import")
    async def import_cfg(data: dict = Body(...), _: str = Depends(require_admin)) -> dict:
        for section, values in data.items():
            if section in DEFAULTS and isinstance(values, dict):
                db.save_section(section, _coerce(section, values))
        return {"ok": True, "restart_required": True}

    return app


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_PRESETS = ("n8", "ocean", "aurora", "ember", "violet", "graphite", "daylight")
_FONTS = ("plex", "inter", "barlow", "exo2", "rajdhani", "system")      # N8 Theme 2.1 (n8-theme.js)


def _theme(t) -> dict:  # noqa: ANN001
    """Theme-Objekt von N8 Theme 2 prüfen: nur bekannte Schlüssel, Farben als #rrggbb, Zahlen im Bereich."""
    t = t if isinstance(t, dict) else {}
    out = {"preset": t.get("preset") if t.get("preset") in _PRESETS else "n8"}
    for k in ("accent", "accent2", "background", "glow1", "glow2", "glow3", "text", "panel"):
        v = str(t.get(k) or "")
        out[k] = v.lower() if _HEX.match(v) else ""

    def num(k: str, lo: float, hi: float, d: float) -> float:
        try:
            return max(lo, min(hi, float(t.get(k, d))))
        except (TypeError, ValueError):
            return d
    out.update(glow=num("glow", 0, 150, 100), glass=num("glass", 0, 100, 50), radius=num("radius", 0, 28, 22),
               blur=t.get("blur") not in (False, "false", 0))
    out["font"] = t.get("font") if t.get("font") in _FONTS else "plex"
    return out


def _coerce(section: str, values: dict) -> dict:
    """Formularwerte auf die Typen der Standardwerte bringen."""
    out = {}
    for k, v in values.items():
        if k not in DEFAULTS[section]:
            continue
        d = DEFAULTS[section][k]
        try:
            if isinstance(d, bool):
                out[k] = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "ja", "yes")
            elif isinstance(d, int):
                out[k] = int(float(v)) if v not in ("", None) else d
            elif isinstance(d, float):
                out[k] = float(v) if v not in ("", None) else d
            elif isinstance(d, list):
                out[k] = v if isinstance(v, list) else json.loads(v)
            elif isinstance(d, dict):
                out[k] = v if isinstance(v, dict) else json.loads(v)
            else:
                out[k] = "" if v is None else str(v)
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
    return out
