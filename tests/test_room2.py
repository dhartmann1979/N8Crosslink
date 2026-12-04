#!/usr/bin/env python3
"""🚪 Raum 2 (1.38.0): Standardwerte, Geheimnisse, DMR-Talkgroup 2 auf der Verbindung von Raum 1, Raum-Zuordnung im Router.

Der ganze Ablauf (FRN 2 ⇄ TG 9990, Trennung der Räume, DMR belegt, beide Räume gleichzeitig) steckt in tests/sim_e2e.py (Abschnitt F).
"""
import asyncio
import copy
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from n8crosslink.core import Router, net_of, room_of  # noqa: E402
from n8crosslink.db import DEFAULTS, Database  # noqa: E402
from n8crosslink.dmr.port import Dmr2Port, DmrPort  # noqa: E402
from n8crosslink.frn import Frn2Port  # noqa: E402


def main() -> int:
    # Standard: Raum 2 aus, Routing nur innerhalb von Raum 2
    assert DEFAULTS["frn2"]["enabled"] is False and DEFAULTS["dmr2"]["enabled"] is False
    assert DEFAULTS["routes"]["frn2_dmr2"] and DEFAULTS["routes"]["dmr2_frn2"]
    assert not any(k.startswith(("frn2_", "dmr2_")) and k not in ("frn2_dmr2", "dmr2_frn2") for k in DEFAULTS["routes"])
    assert room_of("frn") == room_of("dmr") == room_of("zello") == 1 and room_of("frn2") == room_of("dmr2") == 2
    assert net_of("frn2") == "frn" and net_of("dmr2") == "dmr" and net_of("zello") == "zello"

    tmp = tempfile.mkdtemp()
    db = Database(os.path.join(tmp, "t.db"), key=None)
    db.save_section("frn2", {"enabled": True, "password": "geheim2", "net": "Parrot"})
    cfg = db.load_config()
    assert cfg["frn2"]["password"] == "geheim2"
    assert Database.public_config(cfg)["frn2"]["password"] == "********", "Passwort von Raum 2 darf nie zur Seite"
    db.save_section("frn2", {"password": ""})                       # leer = unverändert
    assert db.load_config()["frn2"]["password"] == "geheim2"

    async def ports() -> None:
        c = copy.deepcopy(DEFAULTS)
        c["dmr"].update(enabled=True, src_id=2620001, slot=2, tg_rx=262)
        c["dmr2"].update(enabled=True, slot=1, tg_rx=9990, tg_tx=9990, src_id=0)
        r = Router(db, c)
        main_ = DmrPort(r, c, None)
        d2 = Dmr2Port(r, c, None, link=main_)
        assert d2.link is main_ and main_.subs == [d2] and d2.link_port is main_ and main_.link_port is main_
        assert d2.section["src_id"] == 2620001, "Quell-ID 0 = wie Raum 1"
        assert d2.section["host"] == c["dmr"]["host"] and d2.section["peer_id"] == c["dmr"]["peer_id"]
        assert d2.enabled and d2.configured
        assert d2.matches(1, 9990) and not d2.matches(2, 9990) and not d2.matches(1, 262)
        main_.section["tg_rx"] = 0                                    # Raum 1 hört „alle“ – TG 9990 gehört trotzdem Raum 2
        assert main_.matches(1, 9990) is False and main_.matches(2, 9990) is True
        c2 = copy.deepcopy(c)
        c2["dmr"]["enabled"] = False
        assert not Dmr2Port(Router(db, c2), c2, None, link=DmrPort(Router(db, c2), c2, None)).enabled, "ohne DMR in Raum 1 kein Raum 2"
        c3 = copy.deepcopy(c)
        c3["dmr2"]["tg_rx"] = 0
        p3 = Dmr2Port(Router(db, c3), c3, None, link=DmrPort(Router(db, c3), c3, None))
        await p3.start()
        assert not p3.online and p3.state == "keine Talkgroup"
        f2 = Frn2Port(r, c)
        assert f2.key == "frn2" and f2.section is c["frn2"]
        c["frn2"].update(enabled=True, net="")
        await f2.start()
        assert f2.state == "kein Raum" and not f2.main_task
        # Klangaufbereitung je Raum mit eigenem Zustand
        assert r._chain("frn2", "in") is not r._chain("frn", "in")
    asyncio.run(ports())
    print("✅ Raum 2: Standardwerte, Geheimnisse, DMR-Talkgroup 2, Raum-Zuordnung ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
