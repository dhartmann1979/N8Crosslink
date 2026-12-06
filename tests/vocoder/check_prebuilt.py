#!/usr/bin/env python3
"""Prüft, dass die fertigen Rust-Worker (third_party/n8schicht-vocoder/prebuilt) zum Quelltext passen.
Nach Änderungen am Rust-Code: third_party/n8schicht-vocoder/rust/build-prebuilt.sh"""
import glob, hashlib, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V = os.path.join(ROOT, "third_party", "n8schicht-vocoder")
R = os.path.join(V, "rust")
src = b"".join(open(p, "rb").read() for p in [os.path.join(R, "Cargo.toml")] + sorted(glob.glob(os.path.join(R, "src", "*.rs")))
               + sorted(glob.glob(os.path.join(R, "src", "bin", "*.rs"))))
want = hashlib.sha256(src).hexdigest()[:16]
have = open(os.path.join(V, "prebuilt", "SOURCE_HASH")).read().strip()
fails = []
if want != have:
    fails.append(f"prebuilt/SOURCE_HASH {have} ≠ Quelltext {want} – build-prebuilt.sh ausführen")
for arch in ("x86_64", "aarch64", "armv7"):
    p = os.path.join(V, "prebuilt", arch, "n8vocoder-worker")
    if not os.access(p, os.X_OK):
        fails.append(f"{arch}: Programm fehlt oder nicht ausführbar")
ver = open(os.path.join(V, "VERSION")).read().strip()
import platform  # noqa: E402
if platform.machine() == "x86_64":
    out = subprocess.run([os.path.join(V, "prebuilt", "x86_64", "n8vocoder-worker"), "--version"], capture_output=True, text=True).stdout
    if f"N8schicht-Vocoder {ver}" not in out:
        fails.append(f"Version: {out.strip()!r} ≠ VERSION {ver}")
print("FEHLER: " + "; ".join(fails) if fails else f"OK – fertige Rust-Worker passen zum Quelltext ({have}, {ver})")
sys.exit(1 if fails else 0)
