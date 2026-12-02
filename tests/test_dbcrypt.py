#!/usr/bin/env python3
"""🔐 N8 DB-Crypt in N8 Crosslink: Datenbank mit SQLCipher verschlüsseln (Assistent, Start, Konsole), Backup/Wiederherstellung
mit verschlüsselter Datenbank, Übersicht der Verbindungen, FRN Master & Backup nur über HTTPS.

  python3 tests/test_dbcrypt.py      (oder pytest)

Braucht das Python-Paket sqlcipher3 (pip install sqlcipher3-binary); ohne wird der Test übersprungen.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from n8crosslink import backup as bk  # noqa: E402
from n8crosslink import frn_cluster, n8_dbcrypt as dc  # noqa: E402
from n8crosslink.db import Database  # noqa: E402

SECRET = b"frn-geheim-4711"


def _skip() -> bool:
    if dc.available():
        return False
    print("SKIP: sqlcipher3 fehlt (pip install sqlcipher3-binary)")
    return True


def _plain_db(d: str) -> Database:
    db = Database(os.path.join(d, "crosslink.db"))
    db.set_user("chef", "chef-passwort", "superadmin")
    db.save_section("frn", {"password": SECRET.decode()})
    db.event("info", "vorher")
    return db


def _encrypt(d: str, salt: str = "AAAAA-BBBBB-CCCCC-DDDDD-EEEEE-FFFFF-GGGGG-HHHHH") -> dict:
    dc.prepare(Path(d), salt, "n8crosslink", "test")
    return dc.apply_pending(Path(d), "crosslink.db")


def _no_plaintext(d: str) -> None:
    for f in os.listdir(d):
        if f.startswith("crosslink.db"):
            raw = Path(d, f).read_bytes()
            assert SECRET not in raw and not raw.startswith(dc.PLAIN_MAGIC), f


def test_encrypt_existing_database():
    if _skip():
        return
    d = tempfile.mkdtemp()
    db = _plain_db(d)
    db.conn.close()
    res = _encrypt(d)
    assert res["ok"] and res["tables"] >= 8, res
    assert oct(os.stat(Path(d, ".dbkey")).st_mode & 0o777) == "0o600"
    _no_plaintext(d)
    assert not Path(d, "crosslink.db.plain-old").exists()
    db = Database(os.path.join(d, "crosslink.db"))          # Schlüssel kommt von selbst aus data/.dbkey
    assert db.encrypted and db.load_config()["frn"]["password"] == SECRET.decode()
    assert db.check_login("chef", "chef-passwort")
    db.event("info", "nachher")                              # auch das WAL ist verschlüsselt
    _no_plaintext(d)
    # ohne Schlüssel: klare Meldung mit dem Befehl zur Wiederherstellung
    os.rename(Path(d, ".dbkey"), Path(d, ".dbkey.weg"))
    try:
        Database(os.path.join(d, "crosslink.db"))
        raise AssertionError("ohne Schlüssel geöffnet")
    except dc.CryptError as e:
        assert "--db-key-recover" in str(e)
    os.rename(Path(d, ".dbkey.weg"), Path(d, ".dbkey"))


def test_new_database_is_created_encrypted():
    if _skip():
        return
    d = tempfile.mkdtemp()
    res = _encrypt(d)                                         # wie der Installer: Schlüssel vor der ersten Datenbank
    assert res["ok"] and res["tables"] == 0
    db = Database(os.path.join(d, "crosslink.db"))
    db.save_section("frn", {"password": SECRET.decode()})
    assert db.encrypted
    _no_plaintext(d)


def test_backup_and_restore_with_encryption():
    if _skip():
        return
    # Backup einer unverschlüsselten Datenbank -> in eine verschlüsselte einspielen
    d1 = tempfile.mkdtemp()
    db1 = _plain_db(d1)
    _, blob_plain = bk.create(db1, d1, "chef-passwort", "chef")
    d2 = tempfile.mkdtemp()
    _encrypt(d2, "Mein eigenes langes Salz für den Test 42")
    db2 = Database(os.path.join(d2, "crosslink.db"))
    db2.save_section("frn", {"password": "anderes"})
    db2.event("info", "wird überschrieben")
    _, dbbytes = bk.inspect(blob_plain, "chef-passwort")
    bk.restore_into(db2, dbbytes)
    assert db2.encrypted and db2.load_config()["frn"]["password"] == SECRET.decode()
    assert [e["text"] for e in db2.events(10)] == ["vorher"]
    db2.event("info", "danach")                              # AUTOINCREMENT läuft weiter
    assert [e["id"] for e in db2.events(10)] == [2, 1]
    _no_plaintext(d2)
    # Backup der verschlüsselten Datenbank: darin eine normale SQLite-Datei (auf jedem Rechner wiederherstellbar)
    _, blob_enc = bk.create(db2, d2, "chef-passwort", "chef")
    assert SECRET not in blob_enc
    m, dbbytes = bk.inspect(blob_enc, "chef-passwort")
    assert dbbytes.startswith(dc.PLAIN_MAGIC) and m["version"]
    d3 = tempfile.mkdtemp()
    db3 = Database(os.path.join(d3, "crosslink.db"))
    bk.restore_into(db3, dbbytes)
    assert not db3.encrypted and db3.load_config()["frn"]["password"] == SECRET.decode()
    assert not any(f.startswith("tmp") for f in os.listdir(d2))


def test_cli_get_and_console_encrypt():
    if _skip():
        return
    d = tempfile.mkdtemp()
    p = os.path.join(d, "crosslink.db")
    db = _plain_db(d)
    db.save_section("general", {"web_port": 8099})
    db.conn.close()
    env = {**os.environ, "N8X_DB": p, "PYTHONPATH": str(ROOT)}
    run = lambda *a, **kw: subprocess.run([sys.executable, "-m", "n8crosslink.cli", *a], cwd=ROOT, env={**env, **kw},  # noqa: E731
                                          capture_output=True, text=True, timeout=120)
    assert run("get", "general", "web_port").stdout.strip() == "8099"
    salt = run("db-salt").stdout.strip()
    assert dc.kind_of(salt) == "generated"
    r = run("db-encrypt", N8X_DBSALT=salt)
    assert r.returncode == 0 and "verschlüsselt" in r.stdout, r.stderr
    _no_plaintext(d)
    assert run("get", "general", "web_port").stdout.strip() == "8099"     # auch verschlüsselt lesbar (für die Shell-Skripte)
    assert run("get", "frn", "port").stdout.strip() == "10024"            # Standardwert, wenn nichts gespeichert ist
    st = json.loads(run("db-status").stdout)
    assert st["encrypted"] and st["fingerprint"]
    # Schlüssel verloren -> aus dem Salz neu anlegen
    fp = st["fingerprint"]
    os.remove(Path(d, ".dbkey"))
    assert run("get", "general", "web_port").returncode == 2
    assert run("db-key-recover", N8X_DBSALT="falsches salz mit genug zeichen 123").returncode == 2
    r = run("db-key-recover", N8X_DBSALT=salt.lower().replace("-", " "))
    assert r.returncode == 0 and fp in r.stdout, r.stderr


def test_web_assistant_and_overview():
    if _skip():
        return
    from fastapi.testclient import TestClient

    from n8crosslink.app import Bridge
    from n8crosslink.web.server import create_app
    d = tempfile.mkdtemp()
    db = _plain_db(d)
    db.set_user("helfer", "helfer-passwort", "admin")
    bridge = Bridge(db)
    c = TestClient(create_app(bridge), headers={"X-N8": "1"})
    assert c.get("/api/admin/dbcrypt").status_code == 401
    assert c.post("/api/login", json={"username": "helfer", "password": "helfer-passwort"}).status_code == 200
    st = c.get("/api/admin/dbcrypt").json()
    assert st["available"] and not st["encrypted"] and st["banner"] and st["key_path"] == "data/.dbkey"
    assert c.post("/api/admin/dbcrypt/salt").status_code == 403                    # nur Superadmins
    assert c.post("/api/admin/dbcrypt/later").json()["ok"]
    assert not c.get("/api/admin/dbcrypt").json()["banner"]                        # 7 Tage Ruhe
    c.post("/api/logout")
    assert c.post("/api/login", json={"username": "chef", "password": "chef-passwort"}).status_code == 200
    salt = c.post("/api/admin/dbcrypt/salt").json()["salt"]
    assert c.post("/api/admin/dbcrypt/check", json={"salt": "zu kurz"}).status_code == 400
    chk = c.post("/api/admin/dbcrypt/check", json={"salt": salt.lower()}).json()
    assert chk["salt"] == salt and chk["kind"] == "generated" and len(chk["fingerprint"]) == 9
    assert c.post("/api/admin/dbcrypt/start", json={"salt": salt, "confirm": salt[:-1] + "X", "password": "chef-passwort"}).status_code == 400
    assert c.post("/api/admin/dbcrypt/start", json={"salt": salt, "confirm": salt, "password": "falsch"}).status_code == 401
    exit_ = os._exit
    os._exit = lambda code: None                     # der Neustart des Dienstes wäre hier das Ende des Tests
    try:
        r = c.post("/api/admin/dbcrypt/start", json={"salt": salt, "confirm": salt.replace("-", " "), "password": "chef-passwort"})
    finally:
        os._exit = exit_
    assert r.status_code == 200 and r.json()["fingerprint"] == chk["fingerprint"] and r.json()["mode"] == "encrypt"
    assert c.get("/api/admin/dbcrypt").json()["pending"]
    # Übersicht der Verbindungen
    o = c.get("/api/admin/crypto").json()
    ids = {x["id"]: x for x in o["links"]}
    assert ids["web"]["status"] == "warn" and ids["frn"]["status"] == "proto" and ids["dmr"]["status"] == "proto"
    assert ids["frn-cluster"]["status"] == "ok" and ids["update"]["status"] == "ok" and ids["feed"]["status"] == "off"
    assert ids["legal"]["peer"] == "www.auf-der-nachtschicht.de"
    # der nächste Start verschlüsselt
    res = dc.apply_pending(Path(d), "crosslink.db")
    assert res["ok"]
    _no_plaintext(d)


def test_crypto_overview_rows():
    from n8crosslink.db import DEFAULTS
    from n8crosslink.web import cryptostat
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg["general"].update(web_host="127.0.0.1", portal_feed=True, portal_feed_key="x" * 40)
    cfg["zello"].update(enabled=True, server="ws://zello.example.org/ws")
    cfg["vocoder"].update(vocoder_mode="ambeserver", ambeserver_host="8.8.4.4")
    rows = {r["id"]: r for r in cryptostat.links(cfg, push_url="https://www.example.org/api/n8/feed/push",
                                                 legal_url="https://www.example.org", sites=["crosslink.example.org"])}
    assert rows["web"]["status"] == "ok" and rows["feed"]["status"] == "ok" and "HTTPS" in rows["feed"]["transport"]
    assert rows["zello"]["status"] == "warn" and rows["zello"]["fix"]
    assert rows["vocoder"]["status"] == "proto" and "Internet" in rows["vocoder"]["text"]
    cfg["general"]["web_host"] = "0.0.0.0"
    assert cryptostat.links(cfg, sites=["crosslink.example.org"])[0]["status"] == "warn"


def test_frn_cluster_https_only_outside_lan():
    seen = []
    orig = frn_cluster._get
    frn_cluster._get = lambda url: seen.append(url)            # nichts erreichbar
    try:
        frn_cluster.dashboard("frn.example.org", "/api/info")
        frn_cluster.dashboard("192.168.79.24", "/api/info")
    finally:
        frn_cluster._get = orig
    assert seen == ["https://frn.example.org/api/info", "https://192.168.79.24/api/info", "http://192.168.79.24/api/info"]
    assert frn_cluster.is_lan("10.0.0.1") and frn_cluster.is_lan("::1") and not frn_cluster.is_lan("8.8.8.8")


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
            print("✔", name)
    print(f"{n} Tests ok")
