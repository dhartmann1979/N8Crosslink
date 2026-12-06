#!/usr/bin/env python3
"""Bitgleichheit Rust-Port ⇄ C++-Vorlage des N8schicht-Vocoders.

    python3 tests/vocoder/bitexact.py [--cpp lib/libn8vocoder.so] [--rust …/libn8vocoder.so] [--audio DIR]

Ohne --rust wird die Rust-Bibliothek mit cargo gebaut (third_party/n8schicht-vocoder/rust).
Geprüft: Encoder-Rahmen und Decoder-PCM für alle WAV-Dateien (8 kHz mono) in 3 Pegeln mit den
Profilen „droidstar“ und „n8schicht“, 40 zufällige Regler-Einstellungen und gestörte/zufällige Rahmen."""
import argparse, ctypes, glob, os, random, subprocess, sys, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from n8crosslink.vocoder import PARAMS, PROFILES  # noqa: E402

vp, cp = ctypes.c_void_p, ctypes.c_char_p


def load(p):
    L = ctypes.CDLL(p, mode=ctypes.RTLD_LOCAL)
    L.ambe2_encoder_new.restype = vp; L.ambe2_decoder_new.restype = vp
    L.ambe2_encoder_free.argtypes = [vp]; L.ambe2_decoder_free.argtypes = [vp]
    L.ambe2_encode.argtypes = [vp, cp, cp]; L.ambe2_pack.argtypes = [cp, cp]
    L.ambe2_decode_packed.argtypes = [vp, cp, cp]
    L.ambe2_encoder_set_option.argtypes = [vp, cp, ctypes.c_double]
    L.ambe2_decoder_set_option.argtypes = [vp, cp, ctypes.c_double]
    L.ambe2_version.restype = cp
    return L


def run(L, pcm, eo, do):
    e, d = L.ambe2_encoder_new(), L.ambe2_decoder_new()
    for k, v in eo.items():
        assert L.ambe2_encoder_set_option(e, k.encode(), float(v)) == 0, k
    for k, v in do.items():
        assert L.ambe2_decoder_set_option(d, k.encode(), float(v)) == 0, k
    bits, fr, out = ctypes.create_string_buffer(49), ctypes.create_string_buffer(9), ctypes.create_string_buffer(320)
    frames, pcm_out = [], []
    for i in range(0, len(pcm) - 159, 160):
        L.ambe2_encode(e, pcm[i:i + 160].tobytes(), bits); L.ambe2_pack(bits.raw, fr)
        frames.append(fr.raw); L.ambe2_decode_packed(d, fr.raw, out); pcm_out.append(out.raw)
    L.ambe2_encoder_free(e); L.ambe2_decoder_free(d)
    return frames, b"".join(pcm_out)


def read_wav(p):
    with wave.open(p) as w:
        assert w.getframerate() == 8000 and w.getnchannels() == 1 and w.getsampwidth() == 2, p
        return np.frombuffer(w.readframes(w.getnframes()), "<i2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpp", default=os.path.join(ROOT, "lib", "libn8vocoder.so"))
    ap.add_argument("--rust")
    ap.add_argument("--audio", default=os.path.join(ROOT, "tests", "audio"))
    a = ap.parse_args()
    if not a.rust:
        td = "/tmp/n8vocoder-bitexact"
        subprocess.run(["cargo", "build", "--release", "--lib", "--target-dir", td],
                       cwd=os.path.join(ROOT, "third_party", "n8schicht-vocoder", "rust"), check=True)
        a.rust = os.path.join(td, "release", "libn8vocoder.so")
    A, B = load(a.cpp), load(a.rust)
    print(A.ambe2_version().decode(), "⇄", B.ambe2_version().decode())
    bad, n = 0, 0
    sets = [({}, {}), (PROFILES["n8schicht"]["enc"], PROFILES["n8schicht"]["dec"])]
    files = sorted(glob.glob(os.path.join(a.audio, "**", "*.wav"), recursive=True))
    for f in files:
        x = read_wav(f)
        for g in (1.0, 0.05, 4.0):
            pcm = np.clip(x.astype(np.float64) * g, -32768, 32767).astype("<i2")
            for eo, do in sets:
                n += 1
                if run(A, pcm, eo, do) != run(B, pcm, eo, do):
                    bad += 1; print("ABWEICHUNG", os.path.basename(f), g, eo, do)
    rng = random.Random(1)
    x = read_wav(files[0])
    for t in range(40):
        eo = {k: rng.uniform(lo, hi) for s, k, _, lo, hi, *_ in PARAMS if s == "enc"}
        do = {k: rng.uniform(lo, hi) for s, k, _, lo, hi, *_ in PARAMS if s == "dec"}
        n += 1
        if run(A, x, eo, do) != run(B, x, eo, do):
            bad += 1; print("ABWEICHUNG Zufallsoptionen", t)
    frames, _ = run(A, x, {}, {})
    for t in range(20):
        da, db = A.ambe2_decoder_new(), B.ambe2_decoder_new()
        o1, o2 = ctypes.create_string_buffer(320), ctypes.create_string_buffer(320)
        n += 1
        for i, f in enumerate(frames):
            f = bytearray(f)
            if rng.random() < 0.3:
                for _ in range(rng.randint(1, 8)):
                    f[rng.randrange(9)] ^= 1 << rng.randrange(8)
            if rng.random() < 0.05:
                f = bytearray(rng.randbytes(9))
            if A.ambe2_decode_packed(da, bytes(f), o1) != B.ambe2_decode_packed(db, bytes(f), o2) or o1.raw != o2.raw:
                bad += 1; print("ABWEICHUNG gestörte Rahmen", t, i); break
        A.ambe2_decoder_free(da); B.ambe2_decoder_free(db)
    print(f"{n - bad}/{n} Durchläufe bitgleich ({len(files)} Dateien)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
