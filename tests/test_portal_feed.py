"""📰 Portal-Feed für den adn-frn-server: Live-Zusammenfassung, verschlüsselt mit dem Sync-Schlüssel (n8crosslink/n8feed.py)."""
from __future__ import annotations

import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from n8crosslink import n8feed  # noqa: E402
from tests.test_web_security import make_client  # noqa: E402

KEY = "q" * 32
H = {"X-N8": "1", "Content-Type": n8feed.CTYPE}


def req(key=KEY, ts=None):
    return n8feed.seal({"path": n8feed.PATH, "ts": ts or time.time(), "id": secrets.token_hex(8), "data": {}}, key)


def test_feed_off_wrong_key_and_summary():
    c, bridge = make_client()
    assert c.post(n8feed.PATH, content=req(), headers=H).status_code == 404          # aus
    bridge.db.save_section("general", {"portal_feed": True, "portal_feed_key": KEY})
    assert c.post(n8feed.PATH, content=req("x" * 32), headers=H).status_code == 403
    assert c.post(n8feed.PATH, content=req(ts=1), headers=H).status_code == 403      # abgelaufen
    body = req()
    r = c.post(n8feed.PATH, content=body, headers=H)
    assert r.status_code == 200, r.text
    d = n8feed.unseal(r.content, KEY)["data"]
    assert d["system"] == "crosslink" and d["kpis"][0]["label"] == "Networks online"
    assert c.post(n8feed.PATH, content=body, headers=H).status_code == 403            # nur einmal
    # der Schlüssel erscheint nie in der Konfiguration für das Webinterface
    from n8crosslink.db import Database
    assert Database.public_config(bridge.db.load_config())["general"]["portal_feed_key"] == "********"


def test_network_links_across():
    """🔗 Das Portal schickt die Links des N8-Netzes mit – sie stehen oben im Link-Menü, mit dem N8schicht-Logo."""
    c, bridge = make_client()
    bridge.db.save_section("general", {"portal_feed": True, "portal_feed_key": KEY})
    links = {"links": [{"system": "frn", "title": "Auf der NachtSchicht", "url": "https://www.example.org"},
                       {"system": "hotspot", "title": "Hotspot", "url": "http://192.168.1.5", "local": True},
                       {"system": "nope", "url": "https://x.example"}]}
    bad = n8feed.seal({"path": n8feed.PATH, "ts": time.time(), "id": secrets.token_hex(8), "data": links}, "x" * 32)
    assert c.post(n8feed.PATH, content=bad, headers=H).status_code == 403
    assert c.get("/api/info").json()["net_links"] == []
    ok = n8feed.seal({"path": n8feed.PATH, "ts": time.time(), "id": secrets.token_hex(8), "data": links}, KEY)
    assert c.post(n8feed.PATH, content=ok, headers=H).status_code == 200
    net = c.get("/api/info").json()["net_links"]
    assert [x["system"] for x in net] == ["frn"] and net[0]["logo"] == "/static/n8logos/frn-mini.svg"     # Testclient ist nicht im LAN
    assert c.get("/static/n8logos/frn.svg").status_code == 200


def test_push_to_the_portal_on_change():
    """⚡ Push: das Portal schickt sein Ziel mit, danach meldet sich Crosslink selbst – nur bei Änderung, sonst alle 5 min."""
    c, bridge = make_client()
    bridge.db.save_section("general", {"portal_feed": True, "portal_feed_key": KEY})
    sent = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b"{}"

    def urlopen(rq, timeout=None, context=None):
        sent.append(rq)
        return Answer()
    orig = n8feed.urllib.request.urlopen
    n8feed.urllib.request.urlopen = urlopen
    try:
        target = {"url": "https://www.portal.example/api/n8/feed/push", "id": 3, "min": 1, "beat": 300}
        ok = n8feed.seal({"path": n8feed.PATH, "ts": time.time(), "id": secrets.token_hex(8), "data": {"push": target}}, KEY)
        assert c.post(n8feed.PATH, content=ok, headers=H).status_code == 200
        p = c.app.state.feed_pusher
        p.stop()                                              # im Test von Hand ticken
        assert p.target["url"] == target["url"] and p.target["id"] == 3
        now = time.time() + 5
        p.tick(now)
        assert len(sent) >= 1
        rq = sent[-1]
        assert rq.full_url == target["url"] and rq.get_header("X-n8-feed-widget") == "3"
        msg = n8feed.unseal(rq.data, KEY)
        assert msg["path"] == n8feed.PUSH_PATH and msg["data"]["system"] == "crosslink"
        n = len(sent)
        assert p.tick(now + 2) is False and len(sent) == n    # nichts geändert → nichts gesendet
        assert p.tick(now + 301) is True                      # Lebenszeichen nach 5 min
    finally:
        n8feed.urllib.request.urlopen = orig
