#!/usr/bin/env python3
"""⚖️ Impressum & Datenschutz (N8 Legal): öffentlich lesbar, nur für Admins änderbar, vorbelegt mit Die N8schicht.

  python3 tests/test_legal.py      (oder pytest)
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from n8crosslink.app import Bridge  # noqa: E402
from n8crosslink.db import Database  # noqa: E402
from n8crosslink.web.server import create_app  # noqa: E402


def test_legal_pages_and_admin():
    db = Database(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.set_user("chef", "geheim-passwort", "superadmin")
    c = TestClient(create_app(Bridge(db)), headers={"X-N8": "1"})
    r = c.get("/impressum")
    assert r.status_code == 200 and "Dennis Prohl" in r.text and "info(at)auf-der-nachtschicht.de" in r.text
    d = c.get("/datenschutz").text
    assert "Zello" in d and "FreeRadioID.net" in d
    assert c.get("/api/admin/legal").status_code == 401
    assert c.post("/api/login", json={"username": "chef", "password": "geheim-passwort"}).status_code == 200
    assert c.get("/api/admin/legal").json()["warnings"]
    r = c.post("/api/admin/legal", json={"data": {"name": "Erika Muster", "street": "Weg 1", "zip_city": "12345 Ort"}})
    assert r.status_code == 200 and r.json()["warnings"] == [], r.text
    assert "Erika Muster" in c.get("/impressum").text
    assert c.post("/api/admin/legal", json={"data": {"email": "kaputt"}}).status_code == 400
    assert c.post("/api/admin/legal/reset", json={}).status_code == 200
    assert "Dennis Prohl" in c.get("/impressum").text


# ---------------------------------------------------------------- N8 Legal 1.1: vom Portal übernehmen, Export mit ETag
def _client():
    db = Database(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.set_user("chef", "geheim-passwort", "superadmin")
    app = create_app(Bridge(db))
    return app, TestClient(app, headers={"X-N8": "1"})


def test_legal_takes_over_from_portal_and_exports_with_etag():
    from n8crosslink.web import n8_legal
    app, c = _client()
    r = c.get("/api/legal/export")
    assert r.status_code == 200 and r.headers["etag"].startswith('"n8l-') and r.json()["data"]["name"] == "Dennis Prohl"
    again = c.get("/api/legal/export", headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    assert c.post("/api/admin/legal/sync", json={}).status_code == 401
    src = n8_legal.N8Legal(lambda: {"name": "Erika Muster", "street": "Weg 1", "zip_city": "12345 Ort", "email": "erika@example.org",
                                    "confirmed": True}, lambda d: None, system="Portal",
                           sync_load=lambda: {"instance": "p" * 32}, sync_save=lambda d: None)
    calls = []

    def fetch(url, headers):
        calls.append(dict(headers))
        exp = src.export()
        tag = src.etag(exp)
        if headers.get("If-None-Match") == tag:
            return 304, {"etag": tag}, b""
        return 200, {"etag": tag}, n8_legal.json.dumps(exp).encode()
    app.state.legal._fetch = fetch
    assert c.post("/api/login", json={"username": "chef", "password": "geheim-passwort"}).status_code == 200
    d = c.get("/api/admin/legal").json()
    assert d["sync"]["mode"] == "portal" and d["sync"]["url"] == n8_legal.DEFAULT_SOURCE
    r = c.post("/api/admin/legal/sync", json={}).json()
    assert r["last"]["result"] == "updated" and r["sync"]["inherited"] and "Erika Muster" in c.get("/impressum").text
    assert "Zello" in c.get("/datenschutz").text                     # Vorlage bleibt passend zu N8 Crosslink
    assert c.post("/api/admin/legal/sync", json={}).json()["last"]["result"] == "unchanged" and calls[-1].get("If-None-Match")
    assert c.post("/api/admin/legal", json={"data": {"name": "X"}}).status_code == 400   # übernommen: nur ansehen
    r = c.post("/api/admin/legal/source", json={"mode": "local"}).json()
    assert r["sync"]["mode"] == "local" and "Dennis Prohl" in c.get("/impressum").text
    assert c.post("/api/admin/legal/source", json={"mode": "x"}).status_code == 400


def test_ticker_comes_through_this_server():
    app, c = _client()
    seen = []

    def fetch(url, headers):
        seen.append(url)
        return 200, {}, b'{"enabled": true, "portal": "https://www.auf-der-nachtschicht.de", "items": [{"id": 1, "title": "Hallo"}]}'
    app.state.ticker._fetch = fetch
    d = c.get("/api/n8/ticker").json()
    assert d["enabled"] and d["items"][0]["title"] == "Hallo" and seen == ["https://www.auf-der-nachtschicht.de/api/portal/ticker"]
    c.get("/api/n8/ticker")
    assert len(seen) == 1                                             # viele Besucher, ein Abruf beim Portal
    html = c.get("/").text
    assert "/static/crosslink-boot.js" in html and "N8Kit.ticker(" in c.get("/static/crosslink-boot.js").text   # 1.39: kein Inline-Skript
    assert "version: '1.7.0'" in c.get("/static/n8-kit.js").text


if __name__ == "__main__":
    test_legal_pages_and_admin()
    test_legal_takes_over_from_portal_and_exports_with_etag()
    test_ticker_comes_through_this_server()
    print("ok")
