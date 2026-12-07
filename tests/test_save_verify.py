#!/usr/bin/env python3
"""💾 Speichern wird nachgelesen (1.40.1): was nicht in der Datenbank ankommt, meldet das Webinterface als Fehler, statt still „Gespeichert“."""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from n8crosslink.db import Database  # noqa: E402


def main() -> int:
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "t.db")
    db = Database(path, key=None)
    vals = {"enabled": True, "callsign": "DL0TST", "net": "Parrot", "password": "geheim", "rx_gain_db": 1.5}
    db.save_section("frn2", vals)
    assert db.verify_section("frn2", vals) == [], "frisch gespeichert = angekommen"
    db.save_section("frn", {"callsign": "DL1RAUM"})
    assert db.verify_section("frn", {"callsign": "DL1RAUM", "password": ""}) == [], "leeres Passwort = unverändert, wird nicht geprüft"
    # Ein Wert, der nicht (mehr) in der Datei steht, wird erkannt
    c = sqlite3.connect(path)
    c.execute("DELETE FROM settings WHERE section='frn2' AND key='net'")
    c.commit()
    c.close()
    assert db.verify_section("frn2", vals) == ["net"]
    assert db.verify_section("gibtsnicht", {"a": 1}) == ["a"]
    # Nach einem Neustart (neue Verbindung) ist alles da
    db2 = Database(path, key=None)
    cfg = db2.load_config()
    assert cfg["frn"]["callsign"] == "DL1RAUM" and cfg["frn2"]["callsign"] == "DL0TST" and cfg["frn2"]["password"] == "geheim"
    print("✅ Speichern wird nachgelesen, Fehlendes erkannt, nach Neustart alles da")
    return 0


if __name__ == "__main__":
    sys.exit(main())
