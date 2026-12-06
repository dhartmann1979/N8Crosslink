//! FEC of the 49-bit frame into the 72-bit DMR on-air frame: Golay (24,12) of bits 0..11, scrambled Golay (23,12)
//! of bits 12..23, bits 24..48 uncoded, DMR 4 x 18 interleave.
use crate::tables::{GOLAY_PARITY_ROWS, GOLAY_SYNDROME_CORRECTION};

#[inline]
fn channel_position(i: usize) -> usize {
    4 * i - 71 * (i / 18)
}

pub fn golay23_parity(data: u32) -> u32 {
    let mut parity = 0u32;
    for i in 0..12 {
        if (data >> (11 - i)) & 1 != 0 {
            parity ^= GOLAY_PARITY_ROWS[i];
        }
    }
    parity
}

/// Decodes a (23,12) word; returns the corrected data bits and the error count.
pub fn golay23_decode(code: u32) -> (u32, i32) {
    let mut data = (code >> 11) & 0xfff;
    let syndrome = (golay23_parity(data) ^ code) & 0x7ff;
    let correction = GOLAY_SYNDROME_CORRECTION[syndrome as usize] & 0xfff;
    data ^= correction;
    let left = (golay23_parity(data) ^ code) & 0x7ff;
    (data, (left.count_ones() + correction.count_ones()) as i32)
}

pub fn fec_scramble_mask(first_data: u32) -> u32 {
    let mut state = first_data << 4;
    let mut mask = 0u32;
    for _ in 0..23 {
        let v = state.wrapping_mul(173).wrapping_add(13849);
        state = v & 0xffff;
        mask = (mask << 1) | ((v >> 15) & 1);
    }
    mask
}

pub fn fec_encode_bits(bits49: &[u8], bits72: &mut [u8; 72]) {
    let mut d0 = 0u32;
    let mut d1 = 0u32;
    for i in 0..12 {
        d0 = (d0 << 1) | (bits49[i] & 1) as u32;
    }
    for i in 0..12 {
        d1 = (d1 << 1) | (bits49[12 + i] & 1) as u32;
    }
    let mut code = [0u8; 72];
    let word0 = (golay23_parity(d0) & 0x7ff) | (d0 << 11);
    let mut parity = 0u8;
    for i in 0..23 {
        code[i] = ((word0 >> (22 - i)) & 1) as u8;
        parity ^= code[i];
    }
    code[23] = parity;
    let word1 = fec_scramble_mask(d0) ^ ((golay23_parity(d1) & 0x7ff) | (d1 << 11));
    for i in 0..23 {
        code[24 + i] = ((word1 >> (22 - i)) & 1) as u8;
    }
    for i in 0..25 {
        code[47 + i] = bits49[24 + i] & 1;
    }
    for i in 0..72 {
        bits72[channel_position(i)] = code[i];
    }
}

/// Returns (result, first word errors, second word errors); result is -1 when the first word is unreliable.
pub fn fec_decode_bits(bits72: &[u8; 72], bits49: &mut [u8; 49]) -> (i32, i32, i32) {
    let mut code = [0u8; 72];
    for i in 0..72 {
        code[i] = bits72[channel_position(i)] & 1;
    }
    let mut word = 0u32;
    for i in 0..23 {
        word = (word << 1) | code[i] as u32;
    }
    let (d0, e0) = golay23_decode(word);
    let corrected0 = (golay23_parity(d0) & 0x7ff) | (d0 << 11);
    let parity = (corrected0 & 0x7f_ffff).count_ones() & 1;
    word = 0;
    for i in 24..47 {
        word = (word << 1) | code[i] as u32;
    }
    let (d1, e1) = golay23_decode(fec_scramble_mask(d0) ^ word);
    for i in 0..12 {
        bits49[i] = ((d0 >> (11 - i)) & 1) as u8;
    }
    for i in 0..12 {
        bits49[12 + i] = ((d1 >> (11 - i)) & 1) as u8;
    }
    bits49[24..49].copy_from_slice(&code[47..72]);
    let r = if e0 >= 3 && parity != code[23] as u32 { -1 } else { e1 + e0 };
    (r, e0, e1)
}

/// 7-byte frame -> 9-byte on-air frame.
pub fn fec_encode_frame(frame: &[u8], air: &mut [u8]) {
    let mut bits49 = [0u8; 49];
    let mut bits72 = [0u8; 72];
    for i in 0..49 {
        bits49[i] = (frame[i >> 3] >> (7 - (i & 7))) & 1;
    }
    fec_encode_bits(&bits49, &mut bits72);
    for b in air.iter_mut().take(9) {
        *b = 0;
    }
    for i in 0..72 {
        air[i >> 3] |= bits72[i] << (7 - (i & 7));
    }
}

/// 9-byte on-air frame -> 7-byte frame; returns what fec_decode_bits returns.
pub fn fec_decode_frame(air: &[u8], frame: &mut [u8]) -> i32 {
    let mut bits72 = [0u8; 72];
    let mut bits49 = [0u8; 49];
    for i in 0..72 {
        bits72[i] = (air[i >> 3] >> (7 - (i & 7))) & 1;
    }
    let (r, _, _) = fec_decode_bits(&bits72, &mut bits49);
    for b in frame.iter_mut().take(7) {
        *b = 0;
    }
    for i in 0..49 {
        frame[i >> 3] |= bits49[i] << (7 - (i & 7));
    }
    r
}
