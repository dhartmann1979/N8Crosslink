#!/usr/bin/env python3
"""1.39: Härtung nach Vorbild N8-HotSpot 3.0–3.5 – WebSocket nur von der eigenen Seite, kleine Anfragen, Portal-Feed
nacheinander, Live-Meldungen einmal serialisiert, strenge Content-Security-Policy ohne Inline-Code.

  python3 -m pytest tests/test_hardening_110.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from starlette.websockets import WebSocketDisconnect  # noqa: E402

from n8crosslink import n8feed  # noqa: E402
from tests.test_web_security import login, make_client  # noqa: E402

WEB = ROOT / "n8crosslink" / "web"
INLINE = re.compile(r"""\son(click|change|submit|input|keydown|keyup|error|load|mouse\w+|focus|blur)\s*=\s*\\?["']""", re.I)


def _app_js():
    return [p for p in (WEB / "static").glob("*.js")]


def test_csp_without_unsafe_inline_for_scripts():
    c, _ = make_client()
    csp = c.get("/").headers["content-security-policy"]
    script = next(p for p in csp.split(";") if p.strip().startswith("script-src"))
    assert script.strip() == "script-src 'self'"
    assert "object-src 'none'" in csp and "frame-ancestors 'self'" in csp


def test_no_inline_scripts_or_handlers():
    html = (WEB / "templates" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), "Inline-<script> in index.html"
    assert not INLINE.search(html)
    for f in _app_js():
        m = INLINE.search(f.read_text(encoding="utf-8"))
        assert not m, f"Inline-Handler in {f.name}: {m.group(0)}"


def test_theme_comes_as_data_attribute():
    c, _ = make_client()
    html = c.get("/").text
    m = re.search(r"""<script src="/static/theme-boot\.js[^"]*" data-theme='([^']*)'""", html)
    assert m, "theme-boot.js mit data-theme fehlt"
    import html as _h
    import json
    assert isinstance(json.loads(_h.unescape(m.group(1))), dict)


def test_websocket_from_foreign_page_is_refused():
    c, _ = make_client()
    with pytest.raises(WebSocketDisconnect) as e:
        with c.websocket_connect("/ws", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_text()
    assert e.value.code == 4403
    with c.websocket_connect("/ws", headers={"Origin": "http://testserver"}) as ws:       # eigene Seite
        assert ws.receive_json()["type"] == "state"
    with c.websocket_connect("/ws") as ws:                                                 # ohne Origin: öffentliche Sicht
        assert ws.receive_json()["type"] == "state"
    login(c)
    with pytest.raises(WebSocketDisconnect) as e:
        with c.websocket_connect("/ws/audio", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_text()
    assert e.value.code == 4403


def test_live_message_serialised_once_per_view():
    c, bridge = make_client()
    import json
    with c.websocket_connect("/ws", headers={"Origin": "http://testserver"}) as a, \
            c.websocket_connect("/ws", headers={"Origin": "http://testserver"}) as b:
        a.receive_json(), b.receive_json()
        calls = {"n": 0}
        real = json.dumps

        def counting(*args, **kw):
            calls["n"] += 1
            return real(*args, **kw)
        import n8crosslink.web.server as srv
        srv.json.dumps = counting
        try:
            bridge.router.broadcast({"type": "event", "ts": 1, "level": "info", "text": "hallo"})
            assert a.receive_json()["text"] == "hallo" and b.receive_json()["text"] == "hallo"
        finally:
            srv.json.dumps = real
        assert calls["n"] == 1, calls


def test_request_size_limits():
    c, _ = make_client()
    big = b"x" * (5 * 1024 * 1024)
    assert c.post("/api/login", content=big, headers={"Content-Type": "application/json"}).status_code == 413
    # Backup einspielen darf größer sein (die ganze Datenbank) – hier scheitert es erst an der Anmeldung
    assert c.post("/api/admin/restore", content=big, headers={"Content-Type": "application/json"}).status_code != 413
    # Portal-Feed: höchstens 256 KB
    assert c.post(n8feed.PATH, content=b"x" * (300 * 1024), headers={"Content-Type": n8feed.CTYPE}).status_code == 413


def test_footer_links_have_space():
    css = (WEB / "static" / "crosslink.css").read_text(encoding="utf-8")
    assert "footer .n8legal-links" in css and "footer > .ft-sep" in css


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
