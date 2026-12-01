#!/usr/bin/env python3
"""📰 N8 Ticker: Schlagzeilen des N8-Portals über den eigenen Server – höchstens alle 2 min, bedingt (ETag/304), bereinigt.

  python3 tests/test_n8_ticker.py      (oder pytest)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from n8crosslink.web import n8_ticker  # noqa: E402

FEED = {"enabled": True, "title": "N8-Portal", "portal": "https://www.portal.example",
        "items": [{"id": 7, "title": "Neue Version", "category": "tech", "category_label": "Technik", "icon": "🛠️", "pinned": True,
                   "published_at": 1764500000, "url": "https://www.portal.example/news/7"},
                  {"id": 8, "title": "Böser Link", "url": "javascript:alert(1)", "extra": "weg"},
                  {"id": 9, "title": "   "}]}


class Portal:
    def __init__(self):
        self.calls, self.feed, self.down = [], dict(FEED), False

    def fetch(self, url, headers):
        self.calls.append((url, dict(headers)))
        if self.down:
            raise OSError("nicht erreichbar")
        body = json.dumps(self.feed).encode()
        tag = '"t-%d"' % len(body)
        if headers.get("If-None-Match") == tag:
            return 304, {"etag": tag}, b""
        return 200, {"etag": tag}, body


def test_ticker_fetches_rarely_conditionally_and_cleans():
    p = Portal()
    t = n8_ticker.N8Ticker(lambda: "https://www.portal.example/", ttl=120, fetch=p.fetch)
    d = t.get(now=1000)
    assert p.calls[0][0] == "https://www.portal.example/api/portal/ticker" and d["enabled"]
    assert [n["title"] for n in d["items"]] == ["Neue Version", "Böser Link"]          # leere Titel fallen weg
    assert d["items"][1]["url"] == "" and "extra" not in d["items"][1]                 # nur http(s), nur bekannte Felder
    for s in range(1001, 1100, 7):                                                     # viele Besucher → ein Abruf
        t.get(now=s)
    assert len(p.calls) == 1
    t.get(now=1121)
    assert len(p.calls) == 2 and p.calls[1][1]["If-None-Match"] and t.not_modified == 1  # unverändert → 304, nichts übertragen
    assert t.get(now=1122)["items"][0]["title"] == "Neue Version"


def test_ticker_survives_outage_and_hides_later():
    p = Portal()
    t = n8_ticker.N8Ticker(lambda: "https://www.portal.example", fetch=p.fetch)
    t.get(now=0)
    p.down = True
    assert t.get(now=200)["enabled"] and t.error                                       # letzte Antwort bleibt stehen
    assert t.get(now=4000)["enabled"] is False                                         # nach einer Stunde ausgeblendet
    p.down = False
    p.feed = {"enabled": False, "items": []}
    assert t.get(now=4200)["enabled"] is False


def test_ticker_follows_portal_address_and_rejects_bad_ones():
    p = Portal()
    url = {"u": "https://a.example"}
    t = n8_ticker.N8Ticker(lambda: url["u"], fetch=p.fetch)
    t.get(now=0)
    url["u"] = "https://b.example"
    t.get(now=1)                                                                       # neue Adresse → sofort neu holen
    assert [c[0] for c in p.calls] == ["https://a.example/api/portal/ticker", "https://b.example/api/portal/ticker"]
    url["u"] = "file:///etc/passwd"
    assert t.source() == n8_ticker.DEFAULT_PORTAL + n8_ticker.PATH


if __name__ == "__main__":
    for f in [v for k, v in dict(globals()).items() if k.startswith("test_")]:
        f()
    print("ok")
