"""🆘 N8 Notzugang 1.0: Admin-Zugang für den Notfall vom Portal – kommt im verschlüsselten Portal-Feed, nur als Hash."""
from __future__ import annotations

import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from n8crosslink import n8feed  # noqa: E402
from n8crosslink.web import n8_emergency as n8em  # noqa: E402
from tests.test_web_security import make_client  # noqa: E402

KEY = "q" * 32
H = {"X-N8": "1", "Content-Type": n8feed.CTYPE}
PW = "Notfall-Passphrase-2026"


def send(c, data, key=KEY):
    blob = n8feed.seal({"path": n8feed.PATH, "ts": time.time(), "id": secrets.token_hex(8), "data": data}, key)
    r = c.post(n8feed.PATH, content=blob, headers=H)
    return r, (n8feed.unseal(r.content, key)["data"] if r.status_code == 200 else None)


def em(rev, active=True, pw=PW):
    return n8em.payload({"rev": rev, "active": active, "user": "n8-notzugang", "hash": n8em.make_hash(pw) if active else "", "by": "chef"})


def test_emergency_from_portal_login_and_revoke():
    c, bridge = make_client()
    bridge.db.save_section("general", {"portal_feed": True, "portal_feed_key": KEY})
    assert c.post("/api/login", json={"username": "n8-notzugang", "password": PW}).status_code == 401
    # falscher Schlüssel: nichts kommt an
    r, _ = send(c, {"emergency": em(10)}, "x" * 32)
    assert r.status_code == 403
    r, d = send(c, {"emergency": em(10)})
    assert r.status_code == 200 and d["emergency"]["rev"] == 10 and d["emergency"]["active"]
    x = c.__class__(c.app, headers={"X-N8": "1"})
    assert x.post("/api/login", json={"username": "n8-notzugang", "password": "falsch"}).status_code == 401
    assert x.post("/api/login", json={"username": "n8-notzugang", "password": PW}).status_code == 200
    s = x.get("/api/admin/emergency").json()
    assert s["active"] and s["user"] == "n8-notzugang" and s["events"][0]["kind"] == "login"
    assert bridge.db.user_role("n8-notzugang") == "superadmin"
    _, d = send(c, {})
    assert d["emergency"]["events"][-1]["kind"] == "login"       # Rückmeldung ans Portal
    # Widerruf: Konto und Sitzung weg, ein alter Stand bringt ihn nicht zurück
    r, d = send(c, {"emergency": em(11, active=False)})
    assert not d["emergency"]["active"] and bridge.db.user_role("n8-notzugang") is None
    assert x.get("/api/admin/emergency").status_code == 401
    send(c, {"emergency": em(10)})
    assert c.post("/api/login", json={"username": "n8-notzugang", "password": PW}).status_code == 401


def test_emergency_can_be_refused_here():
    c, bridge = make_client()
    bridge.db.save_section("general", {"portal_feed": True, "portal_feed_key": KEY})
    send(c, {"emergency": em(10)})
    assert c.post("/api/login", json={"username": "chef", "password": "chef-passwort"}).status_code == 200
    assert c.post("/api/admin/emergency", json={"accept": False}).json()["accept"] is False
    x = c.__class__(c.app, headers={"X-N8": "1"})
    assert x.post("/api/login", json={"username": "n8-notzugang", "password": PW}).status_code == 401
    _, d = send(c, {})
    assert d["emergency"]["accept"] is False
