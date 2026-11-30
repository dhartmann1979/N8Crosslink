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


if __name__ == "__main__":
    test_legal_pages_and_admin()
    print("ok")
