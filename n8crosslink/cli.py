"""Kommandozeile für Installer und Wartung.

  python -m n8crosslink.cli --db DB set SECTION KEY WERT
  python -m n8crosslink.cli --db DB admin BENUTZER        (Passwort über stdin)
  python -m n8crosslink.cli --db DB show [SECTION]
  python -m n8crosslink.cli --db DB users
  python -m n8crosslink.cli --db DB get SECTION KEY       (ein Wert, ohne Anführungszeichen – für die Shell-Skripte)

🔐 N8 DB-Crypt (Datenbank verschlüsseln, siehe n8_dbcrypt.py):
  python -m n8crosslink.cli --db DB db-status             Zustand als JSON
  python -m n8crosslink.cli --db DB db-salt               neues Salz erzeugen (wird nirgends gespeichert)
  python -m n8crosslink.cli --db DB db-encrypt            Salz über N8X_DBSALT oder Eingabe – verschlüsselt sofort
  python -m n8crosslink.cli --db DB db-key-recover        Schlüsseldatei aus dem Salz neu anlegen
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

from .db import DEFAULTS, Database
from .web.server import _coerce


def main() -> int:
    ap = argparse.ArgumentParser(prog="n8crosslink-cli")
    ap.add_argument("--db", default=os.environ.get("N8X_DB", "/opt/n8crosslink/data/crosslink.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set")
    s.add_argument("section")
    s.add_argument("key")
    s.add_argument("value")
    a = sub.add_parser("admin")
    a.add_argument("username")
    sh = sub.add_parser("show")
    sh.add_argument("section", nargs="?")
    sub.add_parser("users")
    ik = sub.add_parser("import-zello-key", help="PEM-Private-Key prüfen und in die Datenbank übernehmen")
    ik.add_argument("file")
    ik.add_argument("--issuer", default=None)
    sub.add_parser("zello-key-info")
    vt = sub.add_parser("vocoder-test")
    vt.add_argument("--mode", default=None, help="n8vocoder | usb | ambeserver (Standard: aus der Konfiguration)")
    vt.add_argument("--host", default=None)
    vt.add_argument("--port", type=int, default=None)
    b = sub.add_parser("backup")
    b.add_argument("--out", default=".")
    r = sub.add_parser("restore")
    r.add_argument("file")
    g = sub.add_parser("get")
    g.add_argument("section")
    g.add_argument("key")
    for c in ("db-status", "db-salt", "db-encrypt", "db-key-recover"):
        sub.add_parser(c)
    args = ap.parse_args()
    if args.cmd.startswith("db-"):
        return dbcrypt_cli(args.cmd, args.db)
    if args.cmd == "get":
        return get_value(args.db, args.section, args.key)
    db = Database(args.db)

    if args.cmd == "set":
        if args.section not in DEFAULTS or args.key not in DEFAULTS[args.section]:
            print(f"Unbekannt: {args.section}.{args.key}", file=sys.stderr)
            return 2
        vals = _coerce(args.section, {args.key: args.value})
        db.save_section(args.section, vals)
        return 0
    if args.cmd == "admin":
        pw = sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty() else getpass.getpass("Passwort: ")
        if len(pw) < 8:
            print("Passwort muss mindestens 8 Zeichen haben", file=sys.stderr)
            return 2
        db.set_user(args.username, pw, "superadmin")
        print(f"Superadmin „{args.username}“ gespeichert")
        return 0
    if args.cmd == "show":
        cfg = Database.public_config(db.load_config())
        print(json.dumps(cfg[args.section] if args.section else cfg, indent=2, ensure_ascii=False))
        return 0
    if args.cmd in ("import-zello-key", "zello-key-info"):
        import hashlib

        from cryptography.hazmat.primitives import serialization

        def fingerprint(pem: str) -> str:
            key = serialization.load_pem_private_key(pem.encode(), password=None)
            pub = key.public_key().public_bytes(serialization.Encoding.DER,
                                                serialization.PublicFormat.SubjectPublicKeyInfo)
            return "SHA256:" + hashlib.sha256(pub).hexdigest()[:32]
        if args.cmd == "zello-key-info":
            pem = db.load_config()["zello"].get("private_key") or ""
            if not pem:
                print("kein Zello-Schlüssel in der Datenbank")
                return 1
            print(f"Zello-Schlüssel in der Datenbank: {fingerprint(pem)}")
            return 0
        try:
            with open(args.file) as f:
                pem = f.read().strip() + "\n"
            fp = fingerprint(pem)
        except Exception as e:  # noqa: BLE001
            print(f"Keine gültige PEM-Private-Key-Datei: {e}", file=sys.stderr)
            return 2
        vals = {"private_key": pem, "auth_mode": "key"}
        if args.issuer:
            vals["issuer"] = args.issuer
        db.save_section("zello", vals)
        # Gegenprüfung: genau dieser Schlüssel steht jetzt in der Datenbank
        if fingerprint(db.load_config()["zello"]["private_key"]) != fp:
            print("Gegenprüfung fehlgeschlagen – Datei NICHT löschen", file=sys.stderr)
            return 3
        issuer = db.load_config()["zello"].get("issuer")
        print(f"OK {fp}" + ("" if issuer else " – Hinweis: Issuer fehlt noch (Admin → Zello)"))
        return 0
    if args.cmd == "vocoder-test":
        import asyncio

        from .vocoder import Vocoder, tone_test
        cfg = dict(db.load_config()["vocoder"])
        if args.mode:
            cfg["vocoder_mode"] = args.mode
        m = cfg["vocoder_mode"]
        if args.host:
            cfg["ambeserver_host"] = args.host
        if args.port:
            cfg["ambeserver_port"] = args.port

        async def run() -> int:
            v = Vocoder(cfg)
            await v.start()
            r = await tone_test(v) if v.running else {"ok": False, "frames": 0}
            await v.stop()
            if r["ok"]:
                print(f"OK {m}: {r['ms']} ms je Rahmen, 1 kHz -> {r['hz']} Hz {v.product} {v.version}".strip())
                return 0
            print(f"FEHLER {m}: {r.get('frames', 0)} Rahmen, {r.get('hz', 0)} Hz – {v.product or 'keine Antwort'}")
            return 1
        return asyncio.run(run())
    if args.cmd in ("backup", "restore"):
        from . import backup as bk
        pw = sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty() else getpass.getpass("Superadmin-Passwort: ")
        if args.cmd == "backup":
            supers = [u["username"] for u in db.list_users() if u["role"] == "superadmin"]
            user = next((u for u in supers if db.check_login(u, pw)), None)
            if not user:
                print("Passwort passt zu keinem Superadmin", file=sys.stderr)
                return 2
            name, blob = bk.create(db, os.path.dirname(os.path.abspath(args.db)), pw, user)
            path = os.path.join(args.out, name)
            with open(path, "wb") as f:
                f.write(blob)
            print(f"Backup verschlüsselt gespeichert: {path}")
            return 0
        try:
            with open(args.file, "rb") as f:
                manifest, dbbytes = bk.inspect(f.read(), pw)
            bk.restore_into(db, dbbytes)
        except (OSError, bk.BackupError) as e:
            print(f"Wiederherstellung fehlgeschlagen: {e}", file=sys.stderr)
            return 2
        print(f"Backup vom {manifest.get('created')} (Version {manifest.get('version')}) eingespielt")
        return 0
    if args.cmd == "users":
        for u in db.list_users():
            print(f"{u['username']}\t{u['role']}")
        return 0
    return 1


DBCRYPT_APP = "n8crosslink"          # Kennung für die Schlüsselableitung: gleiches Salz, eigener Schlüssel je N8-System


def get_value(path: str, section: str, key: str) -> int:
    """Einen Wert lesen, ohne etwas anzulegen – auch aus der verschlüsselten Datenbank (ersetzt ``sqlite3 crosslink.db …``)."""
    from pathlib import Path

    from . import n8_dbcrypt as dc
    p = Path(path)
    if section in DEFAULTS and key in DEFAULTS[section]:
        val = DEFAULTS[section][key]
    else:
        val = None
    if p.is_file() and p.stat().st_size:
        try:
            con, _ = dc.connect(p, dc.load_key(p.parent))
            try:
                row = con.execute("SELECT value FROM settings WHERE section=? AND key=?", (section, key)).fetchone()
            finally:
                con.close()
        except Exception as e:  # noqa: BLE001
            print(f"Datenbank nicht lesbar: {e}", file=sys.stderr)
            return 2
        if row:
            val = json.loads(row[0])
    if val is None:
        return 1
    print(val if isinstance(val, str) else json.dumps(val, ensure_ascii=False))
    return 0


def dbcrypt_cli(cmd: str, path: str) -> int:
    """🔐 N8 DB-Crypt auf der Konsole – genutzt von install.sh (neue Installationen sind standardmäßig verschlüsselt)."""
    from pathlib import Path

    from . import n8_dbcrypt as dc
    p = Path(path).resolve()
    data, name = p.parent, p.name
    if cmd == "db-status":
        print(json.dumps(dc.status(data, name), ensure_ascii=False, indent=1))
        return 0
    if cmd == "db-salt":
        print(dc.new_salt())
        return 0
    salt = os.environ.get("N8X_DBSALT")
    if salt is None:
        salt = getpass.getpass("Salz: ")
    try:
        if cmd == "db-key-recover":
            fp = dc.recover(data, name, salt, DBCRYPT_APP, os.environ.get("SUDO_USER") or "console")
            print(f"✔ Schlüsseldatei {data / dc.KEYFILE} neu angelegt – Fingerabdruck {fp}. Dienst starten: systemctl start n8crosslink")
            return 0
        if not dc.available():
            print("✖ SQLCipher (Python-Paket sqlcipher3) fehlt – sudo /opt/n8crosslink/install.sh --fix-perms installiert es.", file=sys.stderr)
            return 3
        data.mkdir(parents=True, exist_ok=True)
        job = dc.prepare(data, salt, DBCRYPT_APP, os.environ.get("SUDO_USER") or "console")
        res = dc.apply_pending(data, name) or {}
        if not res.get("ok"):
            print(f"✖ {res.get('error')}", file=sys.stderr)
            return 2
        print(f"✔ Datenbank verschlüsselt (SQLCipher, AES-256) – Fingerabdruck {job['fingerprint']}")
        return 0
    except dc.CryptError as e:
        print(f"✖ {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
