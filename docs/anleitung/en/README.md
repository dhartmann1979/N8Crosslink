# 📘 N8 Crosslink – Step by step

<sub>Language: [🇩🇪 Deutsch](../de/README.md) · **🇬🇧 English** · [🇫🇷 Français](../fr/README.md) · [🇧🇪 Français (Belgique)](../fr-BE/README.md) · [🇭🇺 Magyar](../hu/README.md) · [🇸🇪 Svenska](../sv/README.md) · [🇳🇱 Nederlands](../nl/README.md) · [🇮🇹 Italiano](../it/README.md) · [🇪🇸 Español](../es/README.md)</sub>

N8 Crosslink connects FRN, DMR and Zello into one common radio network. This guide takes you through the first steps.

> 💡 The yellow numbers in the pictures belong to the numbers in the text.

## Contents

1. [Install](#1-install)
2. [Create the superadmin](#2-create-the-superadmin)
3. [Choose the language](#3-choose-the-language)
4. [Connect FRN](#4-connect-frn)
5. [Connect DMR](#5-connect-dmr)
6. [Set the routing](#6-set-the-routing)
7. [Own domain with HTTPS](#7-own-domain-with-https)
8. [Update](#8-update)
9. [Back up and start over](#9-back-up-and-start-over)
10. [Encrypt the database](#10-encrypt-the-database)
11. [Second room with its own talkgroup](#11-second-room-with-its-own-talkgroup)

## 1. Install

On a Debian or Ubuntu computer (also Raspberry Pi) with sudo rights:

```bash
git clone https://github.com/dhartmann1979/N8Crosslink.git
cd N8Crosslink
sudo ./install.sh
```

The installer sets up program, service, vocoder and permissions under `/opt/n8crosslink`. Afterwards the interface is at `http://<computer>:8080`.

## 2. Create the superadmin

<p align="center"><img src="../img/en/setup.webp" alt="Create the superadmin" width="70%"></p>

On the first visit **Create superadmin** ① appears: username and a password of at least 8 characters, then repeat it. This account may do everything, including restoring backups. Later you log in in the same window.

## 3. Choose the language

<p align="center"><img src="../img/en/lang.webp" alt="Choose the language" width="70%"></p>

At the top right, **🌐 EN ▾** ① opens the language menu ② with nine languages. The choice applies at once and to all N8 interfaces on this server. On the first visit the language of the browser is used.

## 4. Connect FRN

<p align="center"><img src="../img/en/frn.webp" alt="Connect FRN" width="100%"></p>

In the admin area under **1️⃣ Room 1 · main TG → 📻 FRN** ① enter server, port, e-mail and FRN password ②. Choose the **room** from the list that is read directly from the FRN server. No FRN password yet? It can be requested from the SystemManager here.

## 5. Connect DMR

<p align="center"><img src="../img/en/dmr.webp" alt="Connect DMR" width="100%"></p>

Under **1️⃣ Room 1 · main TG → 📡 DMR** ① you find DMR server, peer ID, password and talkgroups ②. With HBlink4-FreeRadioID the password is your personal FreeRadioID password – with the server passphrase the bridge is only a guest and may not transmit on all talkgroups.

## 6. Set the routing

<p align="center"><img src="../img/en/routes.webp" alt="Set the routing" width="100%"></p>

Under **🔀 Routing** ① decide which source goes into which network ②, e.g. FRN → DMR and DMR → FRN. A lock time after transmitting prevents ping-pong between the networks. Changes apply at once.

## 7. Own domain with HTTPS

<p align="center"><img src="../img/en/domains.webp" alt="Own domain with HTTPS" width="100%"></p>

Under **🌐 Network, ports & domains → 🔒 Domains & HTTPS** ① enter a domain that points to the server by DNS, plus an e-mail address for Let’s Encrypt ②. The certificate is fetched and renewed automatically. Ports 80 and 443 must be reachable from the internet.

## 8. Update

<p align="center"><img src="../img/en/update.webp" alt="Update" width="100%"></p>

Under **🖥️ System → ⬆️ Update** ① you see the installed version and whether GitHub has a newer one ②. **⬆️ Install update now** downloads it, then checks the web interface and restores the previous version automatically if something goes wrong. No password is needed for this.

## 9. Back up and start over

<p align="center"><img src="../img/en/backup.webp" alt="Back up and start over" width="100%"></p>

Under **🖥️ System → 💾 Backup & start over** ① create an encrypted backup ② – the key is the superadmin password at the time of the backup. Statistics or all settings can also be reset here.

## 10. Encrypt the database

<p align="center"><img src="../img/en/dbcrypt.webp" alt="Encrypt the database" width="100%"></p>

Under **🖥️ System → 🛡️ Encryption** ① a superadmin starts the assistant ②: generate a salt (or use your own phrase), write it down, type it again, confirm with the superadmin password. The service restarts and encrypts the database with SQLCipher (AES-256). **The salt is stored nowhere** – keep it safe. Below you see how each connection to the other N8 systems is protected. On a new installation the installer asks right away.


## 11. Second room with its own talkgroup

<p align="center"><img src="../img/en/room2.webp" alt="Second room with its own talkgroup" width="100%"></p>

Under **2️⃣ Room 2 · own TG** ① you link a **second FRN room with its own FRN login** to a **second DMR talkgroup** ② – in addition to the main TG. Room 2 stays on its own (nothing goes to room 1 or Zello); DMR uses the same connection, so one room waits while the other one is talking on DMR.

**Example FRN parrot:** in **📻 FRN room 2** enter a separate FRN account and choose the room “Parrot”, in **📡 DMR talkgroup 2** enter e.g. TG **9990**, restart the bridge. Talk on TG 9990 – the parrot plays you back, and the dashboard shows the whole path (DMR 2 → FRN 2 → DMR 2) with level and spectrum.

---

📖 Detailed description (German): [docs/INSTALLATION.md](../../../docs/INSTALLATION.md)
