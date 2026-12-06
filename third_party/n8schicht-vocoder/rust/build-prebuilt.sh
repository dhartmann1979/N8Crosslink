#!/usr/bin/env bash
# Baut den Rust-Worker statisch (musl) für x86_64, aarch64 und armv7 nach ../prebuilt/<arch>/.
# Nötig: rustup-Ziele x86_64-unknown-linux-musl, aarch64-unknown-linux-musl, armv7-unknown-linux-musleabihf.
# Gelinkt wird mit rust-lld (kein Cross-Compiler nötig). Danach: tests/vocoder/check_prebuilt.py
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$HERE/../prebuilt"
TD="${CARGO_TARGET_DIR:-/tmp/n8vocoder-prebuilt}"
export RUSTFLAGS="-C linker=rust-lld -C link-self-contained=yes -C target-feature=+crt-static"
for pair in x86_64:x86_64-unknown-linux-musl aarch64:aarch64-unknown-linux-musl armv7:armv7-unknown-linux-musleabihf; do
  arch="${pair%%:*}"; target="${pair#*:}"
  (cd "$HERE" && cargo build --release --locked --bin n8vocoder-worker --target "$target" --target-dir "$TD")
  install -d "$OUT/$arch"
  install -m 755 "$TD/$target/release/n8vocoder-worker" "$OUT/$arch/n8vocoder-worker"
done
# Quellen-Prüfsumme: zeigt, aus welchem Stand die Programme gebaut sind
(cd "$HERE" && cat Cargo.toml src/*.rs src/bin/*.rs) | sha256sum | cut -c1-16 > "$OUT/SOURCE_HASH"
ls -l "$OUT"/*/n8vocoder-worker
