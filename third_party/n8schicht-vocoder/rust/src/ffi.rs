//! The C API of ambe2.h (same names and semantics as the C++ library), so that libn8vocoder.so can be swapped.
#![allow(clippy::missing_safety_doc)]
use crate::codec::*;
use std::ffi::{c_char, c_int, CStr};
use std::slice;

pub struct Ambe2Stream {
    e: Ambe2Encoder,
    pending: Vec<i16>,
    encoded: usize,
    real: usize,
}

pub const VERSION: &str = concat!("N8schicht-Vocoder ", env!("CARGO_PKG_VERSION"), " (Rust)\0");

unsafe fn name_of<'a>(name: *const c_char) -> Option<&'a str> {
    if name.is_null() {
        return None;
    }
    CStr::from_ptr(name).to_str().ok()
}

#[no_mangle]
pub extern "C" fn ambe2_default_codec() -> c_int {
    0
}

#[no_mangle]
pub extern "C" fn ambe2_codec_name(codec: c_int) -> *const c_char {
    if codec == 0 {
        b"halfrate\0".as_ptr() as *const c_char
    } else {
        std::ptr::null()
    }
}

#[no_mangle]
pub extern "C" fn ambe2_version() -> *const c_char {
    VERSION.as_ptr() as *const c_char
}

#[no_mangle]
pub extern "C" fn ambe2_encoder_new_codec(codec: c_int, _clipped: c_int) -> *mut Ambe2Encoder {
    if codec != 0 {
        return std::ptr::null_mut();
    }
    Box::into_raw(Box::new(Ambe2Encoder::new()))
}

#[no_mangle]
pub extern "C" fn ambe2_encoder_new() -> *mut Ambe2Encoder {
    ambe2_encoder_new_codec(0, 0)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_encoder_free(e: *mut Ambe2Encoder) {
    if !e.is_null() {
        drop(Box::from_raw(e));
    }
}

#[no_mangle]
pub extern "C" fn ambe2_encoder_codec(_e: *const Ambe2Encoder) -> c_int {
    0
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_encoder_set_option(e: *mut Ambe2Encoder, name: *const c_char, value: f64) -> c_int {
    if let (Some(e), Some(n)) = (e.as_mut(), name_of(name)) {
        if e.set_option(n, value) { return 0; }
    }
    -1
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_encode(e: *mut Ambe2Encoder, pcm: *const i16, bits: *mut u8) {
    let Some(e) = e.as_mut() else { return };
    if pcm.is_null() || bits.is_null() {
        return;
    }
    e.encode_bits(slice::from_raw_parts(pcm, SAMPLES), slice::from_raw_parts_mut(bits, BITS));
}

fn to_pcm(x: &[f32], pcm: &mut [i16; SAMPLES]) {
    for i in 0..SAMPLES {
        let v = (x[i] as f64 * 32768.0).round_ties_even();
        pcm[i] = (if v > 32767.0 { 32767.0 } else if v < -32768.0 { -32768.0 } else { v }) as i16;
    }
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_encode_clip(e: *mut Ambe2Encoder, x: *const f32, n: usize, bits: *mut u8) -> usize {
    let Some(e) = e.as_mut() else { return 0 };
    let frames = n / SAMPLES;
    let x = slice::from_raw_parts(x, frames * SAMPLES);
    let out = slice::from_raw_parts_mut(bits, frames * BITS);
    let mut pcm = [0i16; SAMPLES];
    let mut skip = [0u8; BITS];
    for t in 0..frames + ENCODER_DELAY {
        if t < frames {
            to_pcm(&x[t * SAMPLES..], &mut pcm);
        } else {
            pcm = [0; SAMPLES];
        }
        if t >= ENCODER_DELAY {
            e.encode_bits(&pcm, &mut out[(t - ENCODER_DELAY) * BITS..]);
        } else {
            e.encode_bits(&pcm, &mut skip);
        }
    }
    frames
}

#[no_mangle]
pub extern "C" fn ambe2_stream_new_codec(codec: c_int, _clipped: c_int) -> *mut Ambe2Stream {
    if codec != 0 {
        return std::ptr::null_mut();
    }
    Box::into_raw(Box::new(Ambe2Stream { e: Ambe2Encoder::new(), pending: Vec::new(), encoded: 0, real: 0 }))
}

#[no_mangle]
pub extern "C" fn ambe2_stream_new(clipped: c_int) -> *mut Ambe2Stream {
    ambe2_stream_new_codec(0, clipped)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_free(s: *mut Ambe2Stream) {
    if !s.is_null() {
        drop(Box::from_raw(s));
    }
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_set_option(s: *mut Ambe2Stream, name: *const c_char, value: f64) -> c_int {
    if let (Some(s), Some(n)) = (s.as_mut(), name_of(name)) {
        if s.e.set_option(n, value) { return 0; }
    }
    -1
}

impl Ambe2Stream {
    /// One encoder call; returns 1 when it gave a frame of the stream (written as frame `out` of bits).
    fn encode_one(&mut self, pcm: &[i16], bits: &mut [u8], out: usize) -> usize {
        let k = self.encoded;
        self.encoded += 1;
        if k >= ENCODER_DELAY && k - ENCODER_DELAY < self.real {
            self.e.encode_bits(pcm, &mut bits[out * BITS..(out + 1) * BITS]);
            1
        } else {
            let mut skip = [0u8; BITS];
            self.e.encode_bits(pcm, &mut skip);
            0
        }
    }

    fn emit(&mut self, bits: &mut [u8], max_frames: usize, final_: bool) -> usize {
        let mut out = 0usize;
        let mut used = 0usize;
        while self.pending.len() - used >= SAMPLES && (self.encoded < ENCODER_DELAY || out < max_frames) {
            self.real += 1;
            let mut chunk = [0i16; SAMPLES];
            chunk.copy_from_slice(&self.pending[used..used + SAMPLES]);
            out += self.encode_one(&chunk, bits, out);
            used += SAMPLES;
        }
        self.pending.drain(..used);
        if final_ && self.pending.len() < SAMPLES {
            self.pending.clear();
            let zero = [0i16; SAMPLES];
            while out < max_frames && self.encoded < self.real + ENCODER_DELAY {
                out += self.encode_one(&zero, bits, out);
            }
        }
        out
    }
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_push(s: *mut Ambe2Stream, pcm: *const i16, n: usize, bits: *mut u8, max_frames: usize) -> usize {
    let Some(s) = s.as_mut() else { return 0 };
    if n > 0 && !pcm.is_null() {
        s.pending.extend_from_slice(slice::from_raw_parts(pcm, n));
    }
    let out = if max_frames == 0 || bits.is_null() { &mut [][..] } else { slice::from_raw_parts_mut(bits, max_frames * BITS) };
    s.emit(out, max_frames, false)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_flush(s: *mut Ambe2Stream, bits: *mut u8, max_frames: usize) -> usize {
    let Some(s) = s.as_mut() else { return 0 };
    let out = if max_frames == 0 || bits.is_null() { &mut [][..] } else { slice::from_raw_parts_mut(bits, max_frames * BITS) };
    s.emit(out, max_frames, true)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_push_packed(s: *mut Ambe2Stream, pcm: *const i16, n: usize, frames: *mut u8, max_frames: usize) -> usize {
    let mut bits = vec![0u8; max_frames * BITS + 1];
    let k = ambe2_stream_push(s, pcm, n, bits.as_mut_ptr(), max_frames);
    for i in 0..k {
        let f = pack(&bits[i * BITS..]);
        std::ptr::copy_nonoverlapping(f.as_ptr(), frames.add(i * FRAME9), FRAME9);
    }
    k
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_stream_flush_packed(s: *mut Ambe2Stream, frames: *mut u8, max_frames: usize) -> usize {
    let mut bits = vec![0u8; max_frames * BITS + 1];
    let k = ambe2_stream_flush(s, bits.as_mut_ptr(), max_frames);
    for i in 0..k {
        let f = pack(&bits[i * BITS..]);
        std::ptr::copy_nonoverlapping(f.as_ptr(), frames.add(i * FRAME9), FRAME9);
    }
    k
}

#[no_mangle]
pub extern "C" fn ambe2_decoder_new_codec(codec: c_int) -> *mut Ambe2Decoder {
    if codec != 0 {
        return std::ptr::null_mut();
    }
    Box::into_raw(Box::new(Ambe2Decoder::new()))
}

#[no_mangle]
pub extern "C" fn ambe2_decoder_new() -> *mut Ambe2Decoder {
    ambe2_decoder_new_codec(0)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_decoder_free(d: *mut Ambe2Decoder) {
    if !d.is_null() {
        drop(Box::from_raw(d));
    }
}

#[no_mangle]
pub extern "C" fn ambe2_decoder_codec(_d: *const Ambe2Decoder) -> c_int {
    0
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_decoder_set_option(d: *mut Ambe2Decoder, name: *const c_char, value: f64) -> c_int {
    if let (Some(d), Some(n)) = (d.as_mut(), name_of(name)) {
        if d.set_option(n, value) { return 0; }
    }
    -1
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_decode(d: *mut Ambe2Decoder, bits: *const u8, pcm: *mut i16) -> c_int {
    if pcm.is_null() {
        return -1;
    }
    let out = slice::from_raw_parts_mut(pcm, SAMPLES);
    let Some(d) = d.as_mut() else {
        out.fill(0);
        return -1;
    };
    if bits.is_null() {
        return d.decode_erased(out);
    }
    d.decode_bits(slice::from_raw_parts(bits, BITS), out)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_decode_packed(d: *mut Ambe2Decoder, frame9: *const u8, pcm: *mut i16) -> c_int {
    if pcm.is_null() {
        return -1;
    }
    let out = slice::from_raw_parts_mut(pcm, SAMPLES);
    let Some(d) = d.as_mut() else {
        out.fill(0);
        return -1;
    };
    if frame9.is_null() {
        return d.decode_erased(out);
    }
    d.decode9(slice::from_raw_parts(frame9, FRAME9), out)
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_pack(bits: *const u8, frame9: *mut u8) {
    let f = pack(slice::from_raw_parts(bits, BITS));
    std::ptr::copy_nonoverlapping(f.as_ptr(), frame9, FRAME9);
}

#[no_mangle]
pub unsafe extern "C" fn ambe2_unpack(frame9: *const u8, bits: *mut u8) -> c_int {
    unpack(slice::from_raw_parts(frame9, FRAME9), slice::from_raw_parts_mut(bits, BITS))
}
