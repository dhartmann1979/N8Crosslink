#!/usr/bin/env python3
"""Klangmessung des N8schicht-Vocoders: Original → Encoder → AMBE+2 → Decoder → Vergleich mit dem Original.

Nimmt saubere Sprachaufnahmen (Standard: tests/audio/eval, 8 kHz mono) und erzeugt daraus selbst
die Prüffälle: normal (−20 dBFS), laut (−6 dBFS, Spitzen gesättigt), leise (−42 dBFS),
Rauschen (12 dB Abstand, 300–3400 Hz) und Fahrgeräusch (6 dB Abstand, tieffrequent).
Gemessen wird gegen das jeweilige Eingangssignal (so nah wie möglich am Original):

  PESQ-NB  Sprachqualität 1–4,5 (ITU-T P.862, höher = besser)
  ESTOI    Verständlichkeit 0–1 (höher = besser)
  LSD      Log-Spektraldistanz 100–3600 Hz in dB (kleiner = näher am Original)
  MCD      Mel-Cepstral-Distanz in dB (kleiner = näher an der Klangfarbe)

Nötig: numpy, scipy, pesq, pystoi (venv/bin/pip install pesq pystoi).

  python3 tools/vocoder_eval.py                         # Profile n8schicht und droidstar
  python3 tools/vocoder_eval.py --dir eigene/ -v        # eigene Aufnahmen, jede Datei einzeln
  python3 tools/vocoder_eval.py --set enc.voicing_hysteresis=0 --profile n8schicht
"""
from __future__ import annotations

import argparse
import ctypes
import glob
import os
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from n8crosslink.vocoder import PROFILES, find_n8vocoder_lib  # noqa: E402

LAG = 648           # Verzögerung Encoder (2 Rahmen) + Analyse/Synthese in Samples, per Hüllkurve bestimmt
BAND = (100, 3600)  # Bewertungsband: AMBE+2 überträgt bis ≈ 3,65 kHz
vp, cp = ctypes.c_void_p, ctypes.c_char_p


def load(path: str):
    L = ctypes.CDLL(path, mode=ctypes.RTLD_LOCAL)
    L.ambe2_encoder_new.restype = vp; L.ambe2_decoder_new.restype = vp
    L.ambe2_encoder_free.argtypes = [vp]; L.ambe2_decoder_free.argtypes = [vp]
    L.ambe2_encode.argtypes = [vp, cp, cp]; L.ambe2_pack.argtypes = [cp, cp]
    L.ambe2_decode_packed.argtypes = [vp, cp, cp]
    L.ambe2_encoder_set_option.argtypes = [vp, cp, ctypes.c_double]
    L.ambe2_decoder_set_option.argtypes = [vp, cp, ctypes.c_double]
    L.ambe2_version.restype = cp
    return L


def roundtrip(L, x: np.ndarray, enc: dict, dec: dict) -> np.ndarray:
    x16 = np.concatenate([np.clip(x * 32768, -32768, 32767).astype("<i2"), np.zeros(960, "<i2")])
    e, d = L.ambe2_encoder_new(), L.ambe2_decoder_new()
    for k, v in enc.items():
        L.ambe2_encoder_set_option(e, k.encode(), float(v))
    for k, v in dec.items():
        L.ambe2_decoder_set_option(d, k.encode(), float(v))
    bits, fr, out = ctypes.create_string_buffer(49), ctypes.create_string_buffer(9), ctypes.create_string_buffer(320)
    y = []
    for i in range(0, len(x16) - 159, 160):
        L.ambe2_encode(e, x16[i:i + 160].tobytes(), bits); L.ambe2_pack(bits.raw, fr)
        L.ambe2_decode_packed(d, fr.raw, out); y.append(out.raw)
    L.ambe2_encoder_free(e); L.ambe2_decoder_free(d)
    return np.frombuffer(b"".join(y), "<i2").astype(np.float64)[LAG:LAG + len(x)] / 32768


def _spec(x: np.ndarray) -> np.ndarray:
    from scipy.signal import stft
    f, _, S = stft(x, 8000, nperseg=256, noverlap=192)
    return (np.abs(S) ** 2)[(f >= BAND[0]) & (f <= BAND[1])]


def _active(R: np.ndarray) -> np.ndarray:
    e = 10 * np.log10(R.sum(0) + 1e-12)
    return e > e.max() - 35


def lsd(r: np.ndarray, d: np.ndarray) -> float:
    R, D = _spec(r), _spec(d); m = _active(R); R, D = R[:, m], D[:, m]; fl = R.max() * 1e-5
    return float(np.mean(np.sqrt(np.mean((10 * np.log10(np.maximum(R, fl)) - 10 * np.log10(np.maximum(D, fl))) ** 2, 0))))


def mcd(r: np.ndarray, d: np.ndarray) -> float:
    from scipy.fft import dct
    R, D = _spec(r), _spec(d); m = _active(R); n = R.shape[0]
    mf = 2595 * np.log10(1 + np.linspace(BAND[0], BAND[1], n) / 700)
    c = np.linspace(mf[0], mf[-1], 26); w = c[1] - c[0]
    fb = np.array([np.clip(1 - np.abs(mf - k) / w, 0, None) for k in c[1:-1]]); fl = R.max() * 1e-5
    A = dct(0.5 * np.log(fb @ np.maximum(R[:, m], fl)), axis=0, norm="ortho")[1:13]
    B = dct(0.5 * np.log(fb @ np.maximum(D[:, m], fl)), axis=0, norm="ortho")[1:13]
    return float(np.mean(10 / np.log(10) * np.sqrt(2 * np.sum((A - B) ** 2, 0))))


def measure(ref: np.ndarray, deg: np.ndarray) -> dict:
    from pesq import pesq
    from pystoi import stoi
    deg = deg * np.sqrt(np.dot(ref, ref) / max(np.dot(deg, deg), 1e-12))   # Pegel angleichen (Vocoder ist nicht phasentreu)
    return {"pesq": pesq(8000, ref, deg, "nb"), "estoi": stoi(ref, deg, 8000, extended=True), "lsd": lsd(ref, deg), "mcd": mcd(ref, deg)}


def read(path: str) -> np.ndarray:
    with wave.open(path) as w:
        if w.getframerate() != 8000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            sys.exit(f"{path}: bitte 8 kHz, mono, 16 Bit")
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768


def cases(name: str, x: np.ndarray, variants: bool) -> list[tuple[str, np.ndarray]]:
    from scipy.signal import butter, lfilter
    rms = lambda s: float(np.sqrt(np.mean(s ** 2)) + 1e-20)  # noqa: E731
    x = x * (0.1 / rms(x))                                                 # −20 dBFS
    out = [(name, x)]
    if variants:
        rng = np.random.default_rng(7)
        out.append((name + "_laut", np.tanh(x * 10 ** (14 / 20) * 1.2) / 1.2))
        out.append((name + "_leise", x * 10 ** (-22 / 20)))
        w = lfilter(*butter(2, [300 / 4000, 3400 / 4000], "band"), rng.standard_normal(len(x)))
        out.append((name + "_rauschen", x + w * rms(x) / rms(w) * 10 ** (-12 / 20)))
        c = lfilter([1], [1, -0.98], rng.standard_normal(len(x)))
        out.append((name + "_fahrgeraeusch", x + c * rms(x) / rms(c) * 10 ** (-6 / 20)))
    return [(n, np.clip(s, -1, 32767 / 32768)) for n, s in out]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=os.path.join(ROOT, "tests", "audio", "eval"))
    ap.add_argument("--lib", default="", help="libn8vocoder.so (Standard: wie die Bridge sucht)")
    ap.add_argument("--profile", action="append", choices=list(PROFILES), help="Standard: n8schicht und droidstar")
    ap.add_argument("--set", action="append", default=[], help="eigener Wert, z. B. enc.voicing_hysteresis=0")
    ap.add_argument("--no-variants", action="store_true", help="nur die Aufnahmen selbst, ohne laut/leise/Rauschen")
    ap.add_argument("-v", action="store_true", help="jede Datei einzeln")
    a = ap.parse_args()
    lib = a.lib or find_n8vocoder_lib()
    if not lib:
        sys.exit("libn8vocoder.so nicht gefunden (--lib)")
    L = load(lib)
    files = sorted(glob.glob(os.path.join(a.dir, "*.wav")))
    if not files:
        sys.exit(f"keine WAV-Dateien in {a.dir}")
    tests = [c for f in files for c in cases(os.path.basename(f)[:-4], read(f), not a.no_variants)]
    print(f"{L.ambe2_version().decode()} – {len(tests)} Prüffälle aus {len(files)} Aufnahmen")
    for prof in a.profile or ["n8schicht", "droidstar"]:
        enc, dec = dict(PROFILES[prof]["enc"]), dict(PROFILES[prof]["dec"])
        for it in a.set:
            k, v = it.split("=", 1); side, key = k.split(".", 1)
            (enc if side == "enc" else dec)[key] = float(v)
        rows = []
        for name, x in tests:
            m = measure(x, roundtrip(L, x, enc, dec)); rows.append(m)
            if a.v:
                print(f"  {name:34s} PESQ {m['pesq']:.2f}  ESTOI {m['estoi']:.3f}  LSD {m['lsd']:.2f} dB  MCD {m['mcd']:.2f} dB")
        avg = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}
        print(f"{prof:10s} PESQ {avg['pesq']:.3f}  ESTOI {avg['estoi']:.3f}  LSD {avg['lsd']:.2f} dB  MCD {avg['mcd']:.2f} dB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
