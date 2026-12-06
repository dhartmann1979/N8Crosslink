//! The 49-bit frame: nine parameter fields at fixed bit positions, 7-byte packing and the rotated layout.
use crate::tables::{FIELD_BIT_POSITION, FIELD_WIDTH};

pub const FRAME_BITS: usize = 49;
pub const FRAME_BYTES: usize = 7;
pub const FIELD_COUNT: usize = 9;

pub const FIELD_PITCH: usize = 0;
pub const FIELD_VOICING: usize = 1;
pub const FIELD_GAIN: usize = 2;
pub const FIELD_SHAPE_LOW: usize = 3;
pub const FIELD_SHAPE_HIGH: usize = 4;
pub const FIELD_DETAIL1: usize = 5;

pub type FrameFields = [i32; FIELD_COUNT];

pub fn bits_from_bytes(frame: &[u8], bits: &mut [u8; FRAME_BITS]) {
    for i in 0..FRAME_BITS {
        bits[i] = (frame[i >> 3] >> (7 - (i & 7))) & 1;
    }
}

pub fn bytes_from_bits(bits: &[u8], frame: &mut [u8]) {
    for b in frame.iter_mut().take(FRAME_BYTES) {
        *b = 0;
    }
    for i in 0..FRAME_BITS {
        frame[i >> 3] |= (bits[i] & 1) << (7 - (i & 7));
    }
}

pub fn fields_from_bits(bits: &[u8]) -> FrameFields {
    let mut fields = [0i32; FIELD_COUNT];
    for f in 0..FIELD_COUNT {
        let mut v: u32 = 0;
        for k in 0..FIELD_WIDTH[f] as usize {
            v = (v << 1) | (bits[FIELD_BIT_POSITION[f][k] as usize] & 1) as u32;
        }
        fields[f] = v as i32;
    }
    fields
}

pub fn bits_from_fields(fields: &FrameFields, bits: &mut [u8; FRAME_BITS]) {
    for f in 0..FIELD_COUNT {
        let width = FIELD_WIDTH[f] as usize;
        let v = fields[f] as u32;
        for k in 0..width {
            bits[FIELD_BIT_POSITION[f][k] as usize] = ((v >> (width - 1 - k)) & 1) as u8;
        }
    }
}

pub fn standard_from_rotated(rotated: &[u8], standard: &mut [u8; FRAME_BITS]) {
    standard.copy_from_slice(&rotated[..FRAME_BITS]);
    standard[40] = rotated[43];
    standard[41] = rotated[40];
    standard[42] = rotated[41];
    standard[43] = rotated[42];
}

pub fn rotated_from_standard(standard: &[u8; FRAME_BITS], rotated: &mut [u8; FRAME_BITS]) {
    rotated.copy_from_slice(standard);
    rotated[40] = standard[41];
    rotated[41] = standard[42];
    rotated[42] = standard[43];
    rotated[43] = standard[40];
}
