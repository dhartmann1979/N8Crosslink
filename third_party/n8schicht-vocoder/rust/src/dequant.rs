//! The parameter dequantiser: nine frame fields -> pitch, harmonic count, voicing, log2 harmonic amplitudes, gain,
//! predicting the spectral shape from the previous frame. The decoder and the encoder (which tracks what the
//! decoder will predict) keep one DequantState per stream.
use crate::frame::*;
use crate::tables::*;

pub const MAX_HARMONICS: usize = 56;
pub const RESET_HARMONIC_COUNT: i32 = 30;

const HALF_SQRT_HALF: f32 = f32::from_bits(0x3eb504f3);
const TWO_PI: f32 = f32::from_bits(0x40c90fdb);
const VOICE_PITCH_COUNT: i32 = 120;
const TONE_PITCH_END: u32 = 126;
const ERASURE_PITCH_END: u32 = 124;
const TONE_HARMONIC_COUNT: i32 = 14;
const TONE_FUNDAMENTAL: f32 = 0.03125;

/// Prediction weight of the previous frame's shape, gain weights (codebook set of the half-rate codec).
pub const PREDICTION: f32 = f32::from_bits(0x3f266666);
pub const GAIN_WEIGHT: f32 = 1.0;
pub const PREVIOUS_GAIN_WEIGHT: f32 = 0.5;
pub const GAIN_COUNT: usize = 32;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum FrameKind {
    Voice = 0,
    Tone = 1,
    Erasure = 2,
    Reserved = 3,
}

#[derive(Clone, Copy)]
pub struct DequantState {
    pub harmonic_count: i32,
    pub log2_gain: f32,
    pub log2_amplitude: [f32; MAX_HARMONICS + 2],
}

impl Default for DequantState {
    fn default() -> Self {
        DequantState { harmonic_count: RESET_HARMONIC_COUNT, log2_gain: 0.0, log2_amplitude: [0.0; MAX_HARMONICS + 2] }
    }
}

#[derive(Clone, Copy)]
pub struct FrameParams {
    pub kind: FrameKind,
    pub fundamental: f32,
    pub omega: f32,
    pub harmonic_count: i32,
    pub harmonic_voiced: [u8; MAX_HARMONICS + 1],
    pub log2_amplitude: [f32; MAX_HARMONICS + 1],
    pub log2_gain: f32,
    pub fields: FrameFields,
}

impl Default for FrameParams {
    fn default() -> Self {
        FrameParams {
            kind: FrameKind::Voice,
            fundamental: 0.0,
            omega: 0.0,
            harmonic_count: 0,
            harmonic_voiced: [0; MAX_HARMONICS + 1],
            log2_amplitude: [0.0; MAX_HARMONICS + 1],
            log2_gain: 0.0,
            fields: [0; FIELD_COUNT],
        }
    }
}

/// Row `index` of detail codebook `block` (4 floats).
#[inline]
pub fn detail_row(block: usize, index: usize) -> &'static [f32; 4] {
    match block {
        0 => &SHAPE_DETAIL1[index],
        1 => &SHAPE_DETAIL2[index],
        2 => &SHAPE_DETAIL3[index],
        _ => &SHAPE_DETAIL4[index],
    }
}

pub const DETAIL_COUNT: [usize; 4] = [32, 16, 16, 8];

pub fn dequant_shape_residual(harmonic_count: i32, fields: &FrameFields, out: &mut [f32]) {
    let low = &SHAPE_LOW[fields[FIELD_SHAPE_LOW] as usize];
    let high = &SHAPE_HIGH[fields[FIELD_SHAPE_HIGH] as usize];
    let coefficients = [0.0f32, low[0], low[1], low[2], high[0], high[1], high[2], high[3]];
    let mut pairs = [0.0f32; 8];
    let dct8 = &INVERSE_DCT[7];
    for r in 0..8 {
        let mut s = 0.0f32;
        for c in 0..8 {
            s = s + dct8[r][c] * coefficients[c];
        }
        pairs[r] = s;
    }
    let sizes = &BAND_SIZES[harmonic_count as usize];
    let mut pos = 0usize;
    for block in 0..4 {
        let n = sizes[block];
        let mut bc = [0.0f32; 18];
        let a = pairs[2 * block];
        let b = pairs[2 * block + 1];
        bc[0] = (a + b) * 0.5;
        bc[1] = (a - b) * HALF_SQRT_HALF;
        if n >= 3 {
            let count = if n < 6 { n } else { 6 } as usize;
            let row = detail_row(block, fields[FIELD_DETAIL1 + block] as usize);
            bc[2..count].copy_from_slice(&row[..count - 2]);
        } else if n < 1 {
            continue;
        }
        let n = n as usize;
        let dct = &INVERSE_DCT[n - 1];
        for i in 0..n {
            let mut s = 0.0f32;
            for c in 0..n {
                s = s + dct[i][c] * bc[c];
            }
            out[pos] = s;
            pos += 1;
        }
    }
}

pub fn dequant_predict(state: &DequantState, harmonic_count: i32, out: &mut [f32]) {
    let previous_count = state.harmonic_count;
    let mut previous = state.log2_amplitude;
    if harmonic_count > previous_count {
        let last = previous[previous_count as usize];
        for i in (previous_count + 1)..=harmonic_count {
            previous[i as usize] = last;
        }
    }
    previous[0] = previous[1];
    if harmonic_count < 1 {
        return;
    }
    let ratio = previous_count as f32 / (harmonic_count as u32) as f32;
    let rho = PREDICTION;
    for k in 1..=harmonic_count {
        let x = ratio * (k as u32) as f32;
        let i = x as i32;
        let frac = x - (x as i32) as f32;
        let j = if i < MAX_HARMONICS as i32 { i } else { MAX_HARMONICS as i32 };
        let mut a = (1.0 - frac) * rho;
        a = a * previous[i as usize];
        let mut b = frac * rho;
        b = b * previous[(j + 1) as usize];
        out[(k - 1) as usize] = a + b;
    }
}

pub fn dequantize(state: &mut DequantState, fields: &FrameFields, out: Option<&mut FrameParams>) -> FrameKind {
    let pitch = fields[FIELD_PITCH];
    let has_pitch = pitch < VOICE_PITCH_COUNT; // pitch_count of the codebook is 120
    let kind;
    let mut count = 0i32;
    let mut fundamental = 0.0f32;
    if has_pitch {
        kind = FrameKind::Voice;
        fundamental = PITCH_FUNDAMENTAL[pitch as usize];
        count = PITCH_HARMONIC_COUNT[pitch as usize];
    } else if (pitch as u32) < ERASURE_PITCH_END {
        kind = FrameKind::Erasure;
    } else if (pitch as u32) < TONE_PITCH_END {
        kind = FrameKind::Tone;
        count = TONE_HARMONIC_COUNT;
        fundamental = TONE_FUNDAMENTAL;
    } else {
        kind = FrameKind::Reserved;
    }
    if kind == FrameKind::Erasure || kind == FrameKind::Reserved {
        *state = DequantState::default();
        if let Some(o) = out {
            *o = FrameParams::default();
            o.kind = kind;
            o.fields = *fields;
        }
        return kind;
    }
    let new_gain = GAIN_WEIGHT * GAIN_CODEBOOK[fields[FIELD_GAIN] as usize];
    let carried_gain = PREVIOUS_GAIN_WEIGHT * state.log2_gain;
    let mut residual = [0.0f32; 60];
    let mut prediction = [0.0f32; 58];
    dequant_shape_residual(count, fields, &mut residual);
    dequant_predict(state, count, &mut prediction);
    let mut residual_sum = 0.0f32;
    let mut prediction_sum = 0.0f32;
    for i in 0..count as usize {
        residual_sum = residual_sum + residual[i];
        prediction_sum = prediction_sum + prediction[i];
    }
    let half_log2_count = HALF_LOG2_COUNT[count as usize];
    let reciprocal_count = RECIPROCAL_COUNT[count as usize];
    let gain = new_gain + carried_gain;
    state.log2_amplitude = [0.0; MAX_HARMONICS + 2];
    if count >= 1 {
        let mut offset = gain - half_log2_count;
        let residual_mean = residual_sum * reciprocal_count;
        offset = offset - residual_mean;
        let prediction_mean = prediction_sum * reciprocal_count;
        for k in 0..count as usize {
            let mut v = residual[k] + prediction[k];
            v = v - prediction_mean;
            v = offset + v;
            state.log2_amplitude[k + 1] = v;
        }
    }
    state.harmonic_count = count;
    state.log2_gain = gain;
    let o = match out {
        Some(o) => o,
        None => return kind,
    };
    o.kind = kind;
    o.fundamental = fundamental;
    o.omega = fundamental * TWO_PI;
    o.harmonic_count = count;
    o.log2_gain = gain;
    o.fields = *fields;
    o.harmonic_voiced = [0; MAX_HARMONICS + 1];
    o.log2_amplitude = [0.0; MAX_HARMONICS + 1];
    let bands = &VOICING_CODEBOOK[fields[FIELD_VOICING] as usize];
    let mut i = 0usize;
    while (i as i32) < count && i <= MAX_HARMONICS {
        let mut voiced = 0;
        if has_pitch {
            let band = (fundamental * (((i + 1) as u32) as f32 * 16.0)) as i32;
            voiced = bands[if band < 7 { band } else { 7 } as usize];
        }
        o.harmonic_voiced[i] = voiced as u8;
        o.log2_amplitude[i] = state.log2_amplitude[i + 1];
        i += 1;
    }
    kind
}
