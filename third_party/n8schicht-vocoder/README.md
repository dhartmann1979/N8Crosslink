# N8schicht-Vocoder

Software-AMBE+2 (half-rate, DMR) für **N8 Crosslink** – ein Fork des Codecs aus
**[DroidStar](https://github.com/nostar/DroidStar)** von Doug McLain (AD8DP).

| | |
|---|---|
| Version | siehe `VERSION` |
| Herkunft | `github.com/nostar/DroidStar`, Verzeichnis `mbe/`, Commit in `UPSTREAM_COMMIT` |
| Lizenz | **GPL-3.0-or-later** (siehe `LICENSE`); die von mbelib stammenden Teile tragen zusätzlich ihre ISC-Hinweise |
| Schnittstelle | C-API `src/ambe2.h` (`ambe2_encode`, `ambe2_pack`, `ambe2_decode_packed`, `ambe2_*_set_option`, `ambe2_version`) |
| Bauen (C++) | `./build.sh <ziel>/libn8vocoder.so` (g++ ≥ 8, C++17, kein Qt) |
| Rust (seit 2.0.0) | `rust/` – Bibliothek mit derselben C-API, Worker `n8vocoder-worker`, Werkzeug `n8vocoder-tool` |
| Fertige Programme | `prebuilt/{x86_64,aarch64,armv7}/n8vocoder-worker` (statisch, musl), gebaut mit `rust/build-prebuilt.sh` |

## Rust-Port (2.0.0)

`rust/` ist eine Übersetzung der C++-Quellen nach Rust, **bitgleich**: gleiche Rahmen aus dem Encoder, gleiche
Samples aus dem Decoder, für alle Optionen. Geprüft mit `tests/vocoder/bitexact.py` (Sprachdateien in drei Pegeln,
beide Profile, 40 Zufallseinstellungen aller Regler, gestörte und zufällige Rahmen). Dafür hält der Port die
Rechenreihenfolge der C++-Vorlage ein (keine FMA, gleiche Summenreihenfolge, `f32::from_bits` für Hex-Konstanten,
sättigende Umwandlungen wie `to_int32_sat`). Schneller wird es trotzdem: unabhängige Summen laufen nebeneinander
(z. B. 8 YIN-Verzögerungen gleichzeitig, jede in ihrer eigenen, unveränderten Reihenfolge).

| Teil | Datei |
|---|---|
| Tabellen (erzeugt mit `tools/gen_rust_tables.cc` aus den C++-Tabellen) | `src/tables.rs`, `src/enc_tables.rs`, `src/dec_tables.rs` |
| Rahmen, FEC (Golay), Dequantisierer, Formantverstärkung | `src/frame.rs`, `src/fec.rs`, `src/dequant.rs`, `src/enhance.rs` |
| Decoder, Synthese, Optionen | `src/decoder.rs`, `src/synth.rs`, `src/dec_options.rs` |
| Encoder: Analyse, Pitch (Tracker + Netz), Formsuche, Quantisierung | `src/analysis.rs`, `src/pitch.rs`, `src/shape.rs`, `src/encoder.rs`, `src/enc_options.rs` |
| C-API `ambe2_*` (wie `src/ambe2.h`) | `src/ffi.rs`, `src/codec.rs` |
| Worker (Protokoll wie `n8crosslink/ambe_worker.py`, plus Stapel `B`/`C`) | `src/bin/worker.rs` |
| Kommandozeile: `roundtrip`, `encode`, `decode`, `bench` | `src/bin/tool.rs` |

Die Bridge startet `lib/n8vocoder-worker`, wenn vorhanden, sonst wie bisher `n8crosslink.ambe_worker` mit der
C++-Bibliothek. Nach Änderungen am Rust-Code: `rust/build-prebuilt.sh` (braucht nur rustup-Ziele, gelinkt wird mit
`rust-lld`) und `tests/vocoder/check_prebuilt.py`.

## Übernommene Dateien

Alle `*.cc`/`*.h` aus `mbe/` außer `mbevocoder.*` und `vocoder_tables.h` (die gehören zur
DroidStar-App, brauchen IMBE/Qt und werden für AMBE+2 half-rate nicht benötigt).

## Änderungen gegenüber DroidStar

1. `src/decoder_synth.cc`: `#include <QtGlobal>` entfernt; die portable 64×64→128-Bit-
   Multiplikation wird jetzt für **alle** Compiler ohne `__int128` benutzt (bisher nur
   Android-ARMv7 über Qt-Makros). Damit baut der Codec auch auf 32-Bit-ARM (Raspberry Pi
   OS armhf, Tinker Board). Bitgleichheit mit dem `__int128`-Weg geprüft
   (10 Mio. Zufallswerte + Grenzfälle; komplette Encode/Decode-Ausgabe identisch).
2. `src/ambe2.cc`: `ambe2_version()` definiert (im Original nur deklariert); Text kommt aus
   `N8X_AMBE2_VERSION` (setzt `build.sh`).
3. **Seit 1.1.0: schnellerer, schlankerer Encoder** (aus dem Funkgeräte-Vocoder, N8-OpenGD77
   `firmware/n8-vocoder`, dort mit Messwerten und Werkzeugen):
   - Pitch-Netz mit beschnittener erster Schicht (`n8_pitch_net.*` statt `enc_pitch_net.cc`,
     erzeugt mit `tools/mknet_fw.py 95 4`), Skalarprodukte zu zweit (SMLAD auf ARM);
   - Analysefenster ohne große Tabellen (`analysis_bins.cc` + Gewichte bei Bedarf);
   - Formbasis je Harmonischenzahl bei Bedarf; Tracker-Übergänge nach Abstand, beschnittene Viterbi-Suche;
   - `tables::cosine()` / `tables::inverse_dct_at()` als Zugriff (die Firmware nutzt dahinter kompakte Tabellen);
   - optional `-DN8_FIT_DECIMATE=16` (nur Firmware: weniger Rechenzeit, etwas gröbere Pitch-Suche).
   Encoder ca. 28 % schneller, PESQ 2,913 statt 2,894. Der Decoder ist unverändert.

Die Klang-Abstimmung „N8schicht“ ändert **keinen** Code – sie setzt Optionen über
`ambe2_decoder_set_option()` (siehe `n8crosslink/vocoder.py`, `PROFILES`). Die
Höhen-Ergänzung 3,65–4 kHz läuft in der Bridge (`n8crosslink/audio/dsp.py`,
`BandwidthExtender`). Beschreibung und Messwerte: [`docs/VOCODER.md`](../../docs/VOCODER.md).

## Aktualisieren

`tools/update_n8vocoder.sh <commit>` holt einen neuen DroidStar-Stand, kopiert die Dateien,
spielt die Änderungen 1–2 wieder ein und baut zur Probe. Änderung 3 betrifft viele Dateien und muss danach von Hand
(aus N8-OpenGD77 `firmware/n8-vocoder/src`) wieder eingespielt werden.
