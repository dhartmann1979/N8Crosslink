//! N8schicht-Vocoder: software AMBE+2 half-rate (DMR) encoder and decoder, a Rust port of the C++ codec in
//! `third_party/n8schicht-vocoder/src` (a fork of the DroidStar `mbe` codec, GPL-3.0-or-later).
//!
//! The port is bit-exact: with the same options it writes the same frames and the same audio as the C++ library
//! (`tests/vocoder_bitexact.py` checks it). The arithmetic keeps the C++ order of operations on purpose
//! (no reassociation, no fused multiply-add).
#![allow(clippy::needless_range_loop, clippy::too_many_arguments, clippy::manual_range_contains)]

pub mod analysis;
pub mod codec;
pub mod consts;
pub mod dec_options;
pub mod dec_tables;
pub mod decoder;
pub mod dequant;
pub mod enc_options;
pub mod enc_tables;
pub mod encoder;
pub mod enhance;
pub mod fastmath;
pub mod fec;
pub mod ffi;
pub mod fft;
pub mod frame;
pub mod pitch;
pub mod postfilter;
pub mod shape;
pub mod synth;
pub mod tables;
pub mod wav;

pub use codec::{Ambe2Decoder, Ambe2Encoder};
