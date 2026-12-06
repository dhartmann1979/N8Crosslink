//! Spectral (formant) enhancement of the harmonic amplitudes, shared by the decoder and the encoder's rescoring.
use crate::dequant::{FrameParams, MAX_HARMONICS};
use crate::fastmath::*;
use crate::tables::COSINE;

const RESPONSE_SCALE: f32 = f32::from_bits(0x404104fb);
const LOG2_FLOOR: f32 = f32::from_bits(0x2b8cbccc);
const TILT_START: f32 = f32::from_bits(0xbf266666);
const TILT_WIDTH: f32 = f32::from_bits(0x3eb33334);
const TILT_LOG2_GAIN: f32 = f32::from_bits(0x3f0ccccd);

#[derive(Clone, Copy)]
pub struct EnhanceOptions {
    pub mode: i32,
    pub strength: f32,
    pub min_weight: f32,
    pub max_weight: f32,
    pub bypass_divisor: i32,
    pub power_high: f32,
    pub power_low: f32,
    pub split_frequency: f32,
}

impl Default for EnhanceOptions {
    fn default() -> Self {
        EnhanceOptions {
            mode: 1,
            strength: 0.5,
            min_weight: 0.3,
            max_weight: 2.0,
            bypass_divisor: 0,
            power_high: 0.85,
            power_low: 0.6,
            split_frequency: 0.125,
        }
    }
}

#[inline]
fn harmonic_cosine(fundamental: f32, harmonic: f32) -> f32 {
    let mut phase = fundamental * harmonic;
    phase = phase * 8192.0;
    phase = phase + 0.5;
    COSINE[((phase as i64) & 8191) as usize]
}

/// Enhances amplitude[1..=L] (linear) in place.
pub fn enhance_formants(options: &EnhanceOptions, fundamental: f32, omega: f32, harmonic_count: i32, amplitude: &mut [f32]) {
    if options.mode != 1 {
        return;
    }
    let count = harmonic_count;
    if count < 1 {
        return;
    }
    let count = count as usize;
    let mut r0 = 0.0f32;
    let mut r1 = 0.0f32;
    for l in 1..=count {
        let power = amplitude[l] * amplitude[l];
        r0 = r0 + power;
        r1 = r1 + power * harmonic_cosine(fundamental, (l as u32) as f32);
    }
    if r0 <= 0.0 {
        return;
    }
    let r0_squared = r0 * r0;
    let r1_squared = r1 * r1;
    let squares = r1_squared + r0_squared;
    let twice_product = r1 * (r0 + r0);
    let difference = r0_squared - r1_squared;
    let mut weight = [0.0f32; MAX_HARMONICS + 8];
    let every = options.bypass_divisor;
    let mut bypass_limit = every as u32;
    for l in 1..=count {
        let mut w = 1.0f32;
        let denominator = difference * (r0 * omega);
        let harmonic = (l as u32) as f32;
        'store: {
            if denominator <= 0.0 {
                break 'store;
            }
            let mut numerator = squares - twice_product * harmonic_cosine(fundamental, harmonic);
            numerator = numerator * RESPONSE_SCALE;
            if numerator <= 0.0 {
                break 'store;
            }
            if amplitude[l] <= 0.0 {
                break 'store;
            }
            let log2_amplitude = fast_log2(amplitude[l]);
            let mut log2_response = fast_log2(numerator / denominator);
            log2_response = log2_response * 0.5;
            let raw = fast_exp2(options.strength * (log2_amplitude + log2_response));
            if every >= 1 && (bypass_limit as i32) <= count as i32 {
                w = 1.0;
            } else {
                w = if raw > options.max_weight {
                    options.max_weight
                } else if raw < options.min_weight {
                    options.min_weight
                } else {
                    raw
                };
            }
            let exponent = if fundamental * harmonic < options.split_frequency { options.power_low } else { options.power_high };
            if exponent != 1.0 {
                w = fast_exp2(exponent * fast_log2(w));
            }
        }
        weight[l] = w;
        bypass_limit = bypass_limit.wrapping_add(every as u32);
    }
    let mut energy = 0.0f32;
    for l in 1..=count {
        let v = amplitude[l] * weight[l];
        amplitude[l] = v;
        energy = energy + v * v;
    }
    let mut scale = 1.0f32;
    if energy > 0.0 {
        scale = fast_sqrt(r0 / energy);
    }
    for l in 1..=count {
        amplitude[l] = scale * amplitude[l];
    }
}

/// log2 amplitudes after enhancement with the default options (and an optional top tilt): out[1..=L].
pub fn shape_log2(frame: &FrameParams, tilt: bool, out: &mut [f32]) {
    let count = frame.harmonic_count;
    let mut amplitude = [0.0f32; MAX_HARMONICS + 8];
    for i in 0..count.max(0) as usize {
        amplitude[1 + i] = fast_exp2(frame.log2_amplitude[i]);
    }
    enhance_formants(&EnhanceOptions::default(), frame.fundamental, frame.omega, count, &mut amplitude);
    if tilt {
        for l in 1..=count.max(0) as usize {
            let mut x = (l as u32) as f32 / count as f32;
            x = x + TILT_START;
            x = x / TILT_WIDTH;
            if !(x > 0.0) {
                continue;
            }
            let a = amplitude[l];
            if x > 1.0 {
                x = 1.0;
            }
            x = x * TILT_LOG2_GAIN;
            amplitude[l] = a * fast_exp2(x);
        }
    }
    for i in 0..count.max(0) as usize {
        out[1 + i] = fast_log2(amplitude[1 + i] + LOG2_FLOOR);
    }
}
