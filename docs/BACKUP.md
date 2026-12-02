# Backup & Wiederherstellung

> ## 🔐 WICHTIG – das Superadmin-Passwort ist der Schlüssel
> Jedes Backup ist **vollständig verschlüsselt**. Der Schlüssel ist das **Passwort des Superadmins zum Zeitpunkt des Backups**.
> **Ohne dieses Passwort lässt sich das Backup nicht wiederherstellen** – auch nicht durch den Entwickler.
> Änderst du dein Superadmin-Passwort (Benutzermenü → 🔑 Passwort ändern), gilt für **neue** Backups das neue Passwort, für ältere weiter das alte – mach nach dem Wechsel gleich ein neues Backup.
> Bewahre das Superadmin-Passwort im **Passwortsafe** auf, am besten zusammen mit dem Namen der Backupdatei.
> Wird das Passwort später geändert, brauchen ältere Backups weiterhin das alte Passwort.

## Inhalt

Gesichert wird alles, was N8 Crosslink ausmacht:

* Einstellungen inkl. Zugangsdaten (FRN, DMR, Zello)
* Benutzer
* Last Heard, Statistik, Ereignisse
* ID-Listen, Talkgroups, Avatare

Die Datenbank wird im laufenden Betrieb konsistent kopiert (SQLite-Backup-API).

## 🔐 Mit verschlüsselter Datenbank (N8 DB-Crypt, seit 1.34.0)

Ist die Datenbank mit SQLCipher verschlüsselt ([VERSCHLUESSELUNG.md](VERSCHLUESSELUNG.md)), kommt sie als **normale SQLite-Datei** ins
Backup – das Backup selbst ist ja als Ganzes verschlüsselt. So lässt sich jedes Backup auf **jedem** Rechner einspielen, auch ohne das Salz.
Die Klartextkopie entsteht nur kurz im Temp-Ordner und wird sofort verschlüsselt.

Beim **Einspielen** in eine verschlüsselte Datenbank wird der Inhalt mit dem Schlüssel **dieses** Rechners verschlüsselt; in eine
unverschlüsselte Datenbank kommt er unverschlüsselt. Das Salz gehört nicht ins Backup – bewahre es getrennt auf.

## Format – kein Klartext

```
<name>.n8xbak = "N8XBAK" | Version | Salt (16) | Nonce (12) | AES-256-GCM( tar.gz: crosslink.db, manifest.json, system.json )
Schlüssel     = scrypt(Superadmin-Passwort, Salt, N=2^15, r=8, p=1) → 256 Bit
```

Auch das Manifest (Datum, Version, Umfang) ist verschlüsselt. Ein falsches Passwort und jede Veränderung der Datei fallen beim Entschlüsseln auf (GCM-Authentifizierung).

## Im Webinterface (Admin → 💾 Backup & Neuanfang, nur Superadmin)

* **Backup erstellen:** Superadmin-Passwort eingeben → „Verschlüsseltes Backup erstellen“ → Download `n8crosslink-backup-<rechner>-<datum>.n8xbak`.
* **Wiederherstellen:** Datei und Passwort angeben → **Prüfen** (zeigt Datum, Version, Umfang) → **Wiederherstellen**. Die Bridge startet neu, danach neu anmelden.

## Auf der Kommandozeile

```bash
cd /opt/n8crosslink
sudo -u n8crosslink venv/bin/python -m n8crosslink.cli backup --out /tmp        # fragt das Superadmin-Passwort
sudo -u n8crosslink venv/bin/python -m n8crosslink.cli restore /tmp/<datei>.n8xbak
sudo systemctl restart n8crosslink
```

Beim Neuinstallieren fragt `install.sh` direkt nach einem Backup, und `uninstall.sh` bietet vorher eines an.
