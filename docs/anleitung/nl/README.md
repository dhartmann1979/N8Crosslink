# 📘 N8 Crosslink – Stap voor stap

<sub>Taal: [🇩🇪 Deutsch](../de/README.md) · [🇬🇧 English](../en/README.md) · [🇫🇷 Français](../fr/README.md) · [🇧🇪 Français (Belgique)](../fr-BE/README.md) · [🇭🇺 Magyar](../hu/README.md) · [🇸🇪 Svenska](../sv/README.md) · **🇳🇱 Nederlands** · [🇮🇹 Italiano](../it/README.md) · [🇪🇸 Español](../es/README.md)</sub>

N8 Crosslink verbindt FRN, DMR en Zello tot één gemeenschappelijk radionetwerk. Deze handleiding leidt u door de eerste stappen.

> 💡 De gele cijfers in de afbeeldingen horen bij de cijfers in de tekst.

## Inhoud

1. [Installeren](#1-installeren)
2. [Superadmin aanmaken](#2-superadmin-aanmaken)
3. [Taal kiezen](#3-taal-kiezen)
4. [FRN verbinden](#4-frn-verbinden)
5. [DMR verbinden](#5-dmr-verbinden)
6. [De routering vastleggen](#6-de-routering-vastleggen)
7. [Eigen domein met HTTPS](#7-eigen-domein-met-https)
8. [Bijwerken](#8-bijwerken)
9. [Back-up en opnieuw beginnen](#9-back-up-en-opnieuw-beginnen)
10. [Database versleutelen](#10-database-versleutelen)
11. [Tweede kamer met eigen talkgroup](#11-tweede-kamer-met-eigen-talkgroup)

## 1. Installeren

Op een Debian- of Ubuntu-computer (ook Raspberry Pi) met sudo-rechten:

```bash
git clone https://github.com/dhartmann1979/N8Crosslink.git
cd N8Crosslink
sudo ./install.sh
```

Het installatieprogramma richt programma, dienst, vocoder en rechten in onder `/opt/n8crosslink`. Daarna is de interface bereikbaar op `http://<computer>:8080`.

## 2. Superadmin aanmaken

<p align="center"><img src="../img/nl/setup.webp" alt="Superadmin aanmaken" width="70%"></p>

Bij het eerste bezoek verschijnt **Superadmin aanmaken** ①: gebruikersnaam en een wachtwoord van minstens 8 tekens, daarna herhalen. Dit account mag alles, ook back-ups herstellen. Later meldt u zich in hetzelfde venster aan.

## 3. Taal kiezen

<p align="center"><img src="../img/nl/lang.webp" alt="Taal kiezen" width="70%"></p>

Rechtsboven opent **🌐 NL ▾** ① het taalmenu ② met negen talen. De keuze geldt direct en voor alle N8-interfaces op deze server. Bij het eerste bezoek wordt de taal van de browser gebruikt.

## 4. FRN verbinden

<p align="center"><img src="../img/nl/frn.webp" alt="FRN verbinden" width="100%"></p>

In het beheergedeelte onder **1️⃣ Kamer 1 · hoofd-TG → 📻 FRN** ① voert u server, poort, e-mail en FRN-wachtwoord in ②. De **kamer** kiest u uit de lijst die direct van de FRN-server wordt gelezen. Nog geen FRN-wachtwoord? Dat kunt u hier bij de SystemManager aanvragen.

## 5. DMR verbinden

<p align="center"><img src="../img/nl/dmr.webp" alt="DMR verbinden" width="100%"></p>

Onder **1️⃣ Kamer 1 · hoofd-TG → 📡 DMR** ① staan DMR-server, peer-ID, wachtwoord en talkgroups ②. Bij HBlink4-FreeRadioID is het wachtwoord uw persoonlijke FreeRadioID-wachtwoord – met de passphrase van de server is de brug alleen gast en mag hij niet op alle talkgroups zenden.

## 6. De routering vastleggen

<p align="center"><img src="../img/nl/routes.webp" alt="De routering vastleggen" width="100%"></p>

Onder **🔀 Routering** ① legt u vast welke bron naar welk netwerk gaat ②, bv. FRN → DMR en DMR → FRN. Een vergrendeltijd na het zenden voorkomt pingpong tussen de netwerken. Wijzigingen werken direct.

## 7. Eigen domein met HTTPS

<p align="center"><img src="../img/nl/domains.webp" alt="Eigen domein met HTTPS" width="100%"></p>

Onder **🌐 Netwerk, poorten en domeinen → 🔒 Domeinen en HTTPS** ① voert u een domein in dat via DNS naar de server wijst, plus een e-mailadres voor Let’s Encrypt ②. Het certificaat wordt automatisch opgehaald en vernieuwd. Poorten 80 en 443 moeten vanaf internet bereikbaar zijn.

## 8. Bijwerken

<p align="center"><img src="../img/nl/update.webp" alt="Bijwerken" width="100%"></p>

Onder **🖥️ Systeem → ⬆️ Update** ① ziet u de geïnstalleerde versie en of GitHub een nieuwere heeft ②. **⬆️ Update nu installeren** downloadt hem, controleert daarna de webinterface en zet bij een fout automatisch de vorige versie terug. Hiervoor is geen wachtwoord nodig.

## 9. Back-up en opnieuw beginnen

<p align="center"><img src="../img/nl/backup.webp" alt="Back-up en opnieuw beginnen" width="100%"></p>

Onder **🖥️ Systeem → 💾 Back-up en opnieuw beginnen** ① maakt u een versleutelde back-up ② – de sleutel is het superadmin-wachtwoord op het moment van de back-up. Hier kunt u ook statistieken of alle instellingen terugzetten.

## 10. Database versleutelen

<p align="center"><img src="../img/en/dbcrypt.webp" alt="Database versleutelen" width="100%"></p>

Onder **🖥️ Systeem → 🛡️ Versleuteling** ① start een superadmin de assistent ②: een salt laten maken (of een eigen zin), opschrijven, opnieuw intikken, bevestigen met het superadmin-wachtwoord. De dienst start opnieuw en versleutelt de database met SQLCipher (AES-256). **De salt wordt nergens opgeslagen** – bewaar hem veilig. Daaronder zie je hoe elke verbinding met de andere N8-systemen beschermd is. Bij een nieuwe installatie vraagt het installatieprogramma het meteen.


## 11. Tweede kamer met eigen talkgroup

<p align="center"><img src="../img/nl/room2.webp" alt="Tweede kamer met eigen talkgroup" width="100%"></p>

Onder **2️⃣ Kamer 2 · eigen TG** ① koppelt u een **tweede FRN-kamer met eigen FRN-aanmelding** aan een **tweede DMR-talkgroup** ② – naast de hoofd-TG. Kamer 2 blijft op zichzelf (niets gaat naar kamer 1 of Zello); DMR gebruikt dezelfde verbinding, dus de ene kamer wacht terwijl de andere op DMR praat.

**Voorbeeld FRN-papegaai:** voer onder **📻 FRN-kamer 2** een eigen FRN-account in en kies de kamer „Parrot”, voer onder **📡 DMR-talkgroup 2** bijv. TG **9990** in en herstart de brug. Spreek op TG 9990 – de papegaai speelt u terug, en het dashboard toont de hele weg (DMR 2 → FRN 2 → DMR 2) met niveau en spectrum.

---

📖 Uitgebreide beschrijving (Duits): [docs/INSTALLATION.md](../../../docs/INSTALLATION.md)
