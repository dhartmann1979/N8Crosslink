# 📘 N8 Crosslink – Steg för steg

<sub>Språk: [🇩🇪 Deutsch](../de/README.md) · [🇬🇧 English](../en/README.md) · [🇫🇷 Français](../fr/README.md) · [🇧🇪 Français (Belgique)](../fr-BE/README.md) · [🇭🇺 Magyar](../hu/README.md) · **🇸🇪 Svenska** · [🇳🇱 Nederlands](../nl/README.md) · [🇮🇹 Italiano](../it/README.md) · [🇪🇸 Español](../es/README.md)</sub>

N8 Crosslink förbinder FRN, DMR och Zello till ett gemensamt radionät. Denna guide tar dig genom de första stegen.

> 💡 De gula siffrorna i bilderna hör till siffrorna i texten.

## Innehåll

1. [Installera](#1-installera)
2. [Skapa superadmin](#2-skapa-superadmin)
3. [Välj språk](#3-välj-språk)
4. [Anslut FRN](#4-anslut-frn)
5. [Anslut DMR](#5-anslut-dmr)
6. [Ställ in routningen](#6-ställ-in-routningen)
7. [Egen domän med HTTPS](#7-egen-domän-med-https)
8. [Uppdatera](#8-uppdatera)
9. [Säkerhetskopiera och börja om](#9-säkerhetskopiera-och-börja-om)
10. [Kryptera databasen](#10-kryptera-databasen)
11. [Andra rum med egen talkgroup](#11-andra-rum-med-egen-talkgroup)

## 1. Installera

På en Debian- eller Ubuntu-dator (även Raspberry Pi) med sudo-rättigheter:

```bash
git clone https://github.com/dhartmann1979/N8Crosslink.git
cd N8Crosslink
sudo ./install.sh
```

Installationsprogrammet sätter upp program, tjänst, vocoder och behörigheter under `/opt/n8crosslink`. Därefter nås gränssnittet på `http://<dator>:8080`.

## 2. Skapa superadmin

<p align="center"><img src="../img/sv/setup.webp" alt="Skapa superadmin" width="70%"></p>

Vid första besöket visas **Skapa superadmin** ①: användarnamn och ett lösenord på minst 8 tecken, sedan upprepa det. Detta konto får göra allt, även återställa säkerhetskopior. Senare loggar du in i samma fönster.

## 3. Välj språk

<p align="center"><img src="../img/sv/lang.webp" alt="Välj språk" width="70%"></p>

Uppe till höger öppnar **🌐 SV ▾** ① språkmenyn ② med nio språk. Valet gäller direkt och för alla N8-gränssnitt på denna server. Vid första besöket används webbläsarens språk.

## 4. Anslut FRN

<p align="center"><img src="../img/sv/frn.webp" alt="Anslut FRN" width="100%"></p>

I adminområdet under **1️⃣ Rum 1 · huvud-TG → 📻 FRN** ① anger du server, port, e-post och FRN-lösenord ②. **Rummet** väljer du i listan som läses direkt från FRN-servern. Inget FRN-lösenord än? Det kan begäras hos SystemManager här.

## 5. Anslut DMR

<p align="center"><img src="../img/sv/dmr.webp" alt="Anslut DMR" width="100%"></p>

Under **1️⃣ Rum 1 · huvud-TG → 📡 DMR** ① finns DMR-server, peer-ID, lösenord och talkgroups ②. Med HBlink4-FreeRadioID är lösenordet ditt personliga FreeRadioID-lösenord – med serverns lösenfras är bryggan bara gäst och får inte sända på alla talkgroups.

## 6. Ställ in routningen

<p align="center"><img src="../img/sv/routes.webp" alt="Ställ in routningen" width="100%"></p>

Under **🔀 Routning** ① bestämmer du vilken källa som går till vilket nätverk ②, t.ex. FRN → DMR och DMR → FRN. En spärrtid efter sändning förhindrar pingpong mellan nätverken. Ändringar gäller direkt.

## 7. Egen domän med HTTPS

<p align="center"><img src="../img/sv/domains.webp" alt="Egen domän med HTTPS" width="100%"></p>

Under **🌐 Nätverk, portar och domäner → 🔒 Domäner och HTTPS** ① anger du en domän som pekar på servern via DNS, samt en e-postadress för Let’s Encrypt ②. Certifikatet hämtas och förnyas automatiskt. Portarna 80 och 443 måste kunna nås från internet.

## 8. Uppdatera

<p align="center"><img src="../img/sv/update.webp" alt="Uppdatera" width="100%"></p>

Under **🖥️ System → ⬆️ Uppdatering** ① ser du den installerade versionen och om GitHub har en nyare ②. **⬆️ Installera uppdateringen nu** laddar ner den, kontrollerar sedan webbgränssnittet och återställer automatiskt den tidigare versionen om något går fel. Inget lösenord behövs för detta.

## 9. Säkerhetskopiera och börja om

<p align="center"><img src="../img/sv/backup.webp" alt="Säkerhetskopiera och börja om" width="100%"></p>

Under **🖥️ System → 💾 Säkerhetskopiera och börja om** ① skapar du en krypterad säkerhetskopia ② – nyckeln är superadmin-lösenordet vid tidpunkten för säkerhetskopian. Här kan även statistik eller alla inställningar återställas.

## 10. Kryptera databasen

<p align="center"><img src="../img/en/dbcrypt.webp" alt="Kryptera databasen" width="100%"></p>

Under **🖥️ System → 🛡️ Kryptering** ① startar en superadmin guiden ②: skapa ett salt (eller en egen fras), skriv ner det, skriv det igen, bekräfta med superadmin-lösenordet. Tjänsten startar om och krypterar databasen med SQLCipher (AES-256). **Saltet sparas ingenstans** – förvara det säkert. Nedanför ser du hur varje anslutning till de andra N8-systemen är skyddad. Vid en ny installation frågar installationsprogrammet direkt.


## 11. Andra rum med egen talkgroup

<p align="center"><img src="../img/sv/room2.webp" alt="Andra rum med egen talkgroup" width="100%"></p>

Under **2️⃣ Rum 2 · egen TG** ① kopplar du ett **andra FRN-rum med egen FRN-inloggning** till en **andra DMR-talkgroup** ② – utöver huvud-TG. Rum 2 håller sig för sig själv (inget går till rum 1 eller Zello); DMR använder samma anslutning, så ett rum väntar medan det andra pratar på DMR.

**Exempel FRN-papegoja:** i **📻 FRN-rum 2** anger du ett eget FRN-konto och väljer rummet ”Parrot”, i **📡 DMR-talkgroup 2** anger du t.ex. TG **9990**, starta om bryggan. Prata på TG 9990 – papegojan spelar upp dig igen, och instrumentpanelen visar hela vägen (DMR 2 → FRN 2 → DMR 2) med nivå och spektrum.

---

📖 Utförlig beskrivning (tyska): [docs/INSTALLATION.md](../../../docs/INSTALLATION.md)
