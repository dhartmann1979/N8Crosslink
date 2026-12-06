//! The codec API in Rust terms: encoder and decoder objects that speak 49-bit frames (one bit per byte, on-air
//! order) and 9-byte DMR frames, as the C API ambe2.h does.
use crate::decoder::{DecodedKind, Decoder};
use crate::encoder::Encoder;
use crate::fec;
use crate::frame::*;

pub const SAMPLES: usize = 160;
pub const BITS: usize = 49;
pub const FRAME9: usize = 9;
pub const ENCODER_DELAY: usize = 2;

/// Decoder tuning a new decoder starts from (fitted against the DVSI stick, see ambe2.cc).
pub const DECODER_TUNING: &[(&str, f64)] = &[
    ("output_gain", 2.07),
    ("high_band_tilt", 0.5),
    ("high_band_start", 0.66),
    ("silence_gain", 0.26),
    ("enhance_strength", 0.61),
    ("enhance_min_weight", 0.39),
    ("enhance_max_weight", 1.24),
    ("enhance_power_high", 0.72),
    ("enhance_power_low", 0.2),
    ("enhance_split_frequency", 0.057),
    ("mixed_voiced_share", 1.0),
    ("repeat_high_gain", 1.78),
];

pub struct Ambe2Encoder {
    pub enc: Encoder,
}

impl Default for Ambe2Encoder {
    fn default() -> Self {
        Self::new()
    }
}

impl Ambe2Encoder {
    pub fn new() -> Self {
        Ambe2Encoder { enc: Encoder::new() }
    }

    pub fn set_option(&mut self, name: &str, value: f64) -> bool {
        if !crate::enc_options::set_option(&mut self.enc.options, name, value) {
            return false;
        }
        self.enc.transitions_dirty = true;
        true
    }

    /// 160 samples in, 49 bits out (two frames late).
    pub fn encode_bits(&mut self, pcm: &[i16], bits: &mut [u8]) {
        let fields = self.enc.encode_frame(pcm);
        let mut b = [0u8; FRAME_BITS];
        bits_from_fields(&fields, &mut b);
        if self.enc.options.rotated_layout as i32 == 1 {
            let mut r = [0u8; FRAME_BITS];
            rotated_from_standard(&b, &mut r);
            b = r;
        }
        bits[..FRAME_BITS].copy_from_slice(&b);
    }

    /// 160 samples in, 9-byte DMR frame out (two frames late).
    pub fn encode9(&mut self, pcm: &[i16]) -> [u8; FRAME9] {
        let mut bits = [0u8; BITS];
        self.encode_bits(pcm, &mut bits);
        pack(&bits)
    }
}

/// 49 bits -> 9-byte on-air frame.
pub fn pack(bits: &[u8]) -> [u8; FRAME9] {
    let mut b = [0u8; BITS];
    for i in 0..BITS {
        b[i] = bits[i] & 1;
    }
    let mut frame7 = [0u8; FRAME_BYTES];
    bytes_from_bits(&b, &mut frame7);
    let mut air = [0u8; FRAME9];
    fec::fec_encode_frame(&frame7, &mut air);
    air
}

/// 9-byte on-air frame -> 49 bits; returns the corrected bit errors or -1.
pub fn unpack(frame9: &[u8], bits: &mut [u8]) -> i32 {
    let mut frame7 = [0u8; FRAME_BYTES];
    let r = fec::fec_decode_frame(frame9, &mut frame7);
    let mut b = [0u8; FRAME_BITS];
    bits_from_bytes(&frame7, &mut b);
    bits[..FRAME_BITS].copy_from_slice(&b);
    r
}

pub struct Ambe2Decoder {
    pub dec: Decoder,
}

impl Default for Ambe2Decoder {
    fn default() -> Self {
        Self::new()
    }
}

/// ambe2_decode's return values: 0 voice or silence, 1 erased, 3 tone.
pub fn kind_code(kind: DecodedKind) -> i32 {
    match kind {
        DecodedKind::Erasure => 1,
        DecodedKind::Tone => 3,
        _ => 0,
    }
}

impl Ambe2Decoder {
    pub fn new() -> Self {
        let mut dec = Decoder::new();
        for (n, v) in DECODER_TUNING {
            dec.set(n, *v);
        }
        Ambe2Decoder { dec }
    }

    pub fn set_option(&mut self, name: &str, value: f64) -> bool {
        self.dec.set(name, value)
    }

    pub fn decode_bits(&mut self, bits: &[u8], pcm: &mut [i16]) -> i32 {
        let mut b = [0u8; FRAME_BITS];
        for i in 0..FRAME_BITS {
            b[i] = bits[i] & 1;
        }
        kind_code(self.dec.decode_bits(&b, pcm))
    }

    pub fn decode9(&mut self, frame9: &[u8], pcm: &mut [i16]) -> i32 {
        let mut frame7 = [0u8; FRAME_BYTES];
        fec::fec_decode_frame(frame9, &mut frame7);
        let mut b = [0u8; FRAME_BITS];
        bits_from_bytes(&frame7, &mut b);
        kind_code(self.dec.decode_bits(&b, pcm))
    }

    pub fn decode_erased(&mut self, pcm: &mut [i16]) -> i32 {
        self.dec.decode_erased(pcm);
        1
    }
}
