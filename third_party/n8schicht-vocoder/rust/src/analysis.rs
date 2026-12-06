//! Spectral analysis of the encoder: analysis windows, windowed spectrum, per-pitch harmonic fit cost, YIN, the
//! harmonic fit at one pitch and the band amplitudes of a silent frame. Also the signal history block.
use crate::consts::*;
use crate::enc_tables::*;
use crate::fastmath::*;
use crate::fft::fft512;
use crate::tables::{COSINE, PITCH_FUNDAMENTAL};

pub const PITCH_COUNT: usize = 120;
pub const SPECTRUM_BINS: usize = 257;
pub const FIT_BINS: usize = 244;
pub const SILENCE_BANDS: usize = 14;
pub const MAX_FIT_HARMONICS: usize = 56;
pub const HISTORY_SAMPLES: usize = 1024;
pub const FRAME_SAMPLES: usize = 160;

#[repr(C)]
#[derive(Clone, Copy)]
pub struct Spectrum {
    pub re: [f32; SPECTRUM_BINS],
    pub im: [f32; SPECTRUM_BINS],
}

impl Default for Spectrum {
    fn default() -> Self {
        Spectrum { re: [0.0; SPECTRUM_BINS], im: [0.0; SPECTRUM_BINS] }
    }
}

/// The analysis of one input frame (1151 32-bit words, laid out as in the C++ codec).
#[repr(C)]
#[derive(Clone, Copy)]
pub struct AnalysisSlot {
    pub pitch_spectrum: Spectrum,
    pub amplitude_spectrum: Spectrum,
    pub level_db: f32,
    pub peak: f32,
    pub low_band: i32,
    pub fit_cost: [f32; PITCH_COUNT],
}

impl Default for AnalysisSlot {
    fn default() -> Self {
        AnalysisSlot {
            pitch_spectrum: Spectrum::default(),
            amplitude_spectrum: Spectrum::default(),
            level_db: 0.0,
            peak: 0.0,
            low_band: 0,
            fit_cost: [0.0; PITCH_COUNT],
        }
    }
}

/// The encoder's input history and the analysis of its last three frames in one block. sample(i) reads word i of the
/// block as a float (the analysis windows may read past the newest sample with non-default offset options).
#[repr(C)]
#[derive(Clone)]
pub struct SignalHistory {
    pub samples: [f32; HISTORY_SAMPLES],
    pub frame_count: i64,
    pub slots: [AnalysisSlot; 3],
}

const _: () = assert!(core::mem::size_of::<AnalysisSlot>() == 1151 * 4);
pub const HISTORY_WORDS: usize = HISTORY_SAMPLES + 2 + 3 * 1151;
const _: () = assert!(core::mem::size_of::<SignalHistory>() >= HISTORY_WORDS * 4);

impl Default for SignalHistory {
    fn default() -> Self {
        SignalHistory { samples: [0.0; HISTORY_SAMPLES], frame_count: 0, slots: [AnalysisSlot::default(); 3] }
    }
}

impl SignalHistory {
    #[inline]
    pub fn sample(&self, i: i32) -> f32 {
        if (i as u32) < HISTORY_SAMPLES as u32 {
            return self.samples[i as usize];
        }
        assert!((i as usize) < HISTORY_WORDS);
        // SAFETY: the block is repr(C) and holds HISTORY_WORDS 32-bit words; i is in range.
        unsafe { (self as *const SignalHistory as *const u32).add(i as usize).read_unaligned() }.pipe(f32::from_bits)
    }
}

trait Pipe: Sized {
    fn pipe<R>(self, f: impl FnOnce(Self) -> R) -> R {
        f(self)
    }
}
impl Pipe for u32 {}

#[derive(Clone)]
pub struct AnalysisWindow {
    pub length: i32,
    pub half: i32,
    pub window: &'static [f32],
    pub response: [f32; 513],
    pub silence_first_bin: [i16; SILENCE_BANDS],
    pub silence_bin_count: [i16; SILENCE_BANDS],
    pub silence_norm: [f32; SILENCE_BANDS],
}

#[derive(Clone, Copy)]
pub struct HarmonicFit {
    pub harmonic_count: i32,
    pub band_ratio: [f32; 8],
    pub band_energy: [f32; 8],
    pub band_has_data: [u8; 8],
    pub log2_amplitude: [f32; MAX_FIT_HARMONICS],
    pub log2_rms: [f32; MAX_FIT_HARMONICS],
}

impl Default for HarmonicFit {
    fn default() -> Self {
        HarmonicFit {
            harmonic_count: 0,
            band_ratio: [0.0; 8],
            band_energy: [0.0; 8],
            band_has_data: [0; 8],
            log2_amplitude: [0.0; MAX_FIT_HARMONICS],
            log2_rms: [0.0; MAX_FIT_HARMONICS],
        }
    }
}

#[inline]
fn response_at(an: &AnalysisWindow, p: f32) -> f32 {
    if p <= 0.0 {
        return an.response[0];
    }
    if p >= 512.0 {
        return an.response[512];
    }
    let i = p as i32;
    let fraction = p - (p as i32) as f32;
    an.response[i as usize] + fraction * (an.response[i as usize + 1] - an.response[i as usize])
}

impl AnalysisWindow {
    pub fn new(window: &'static [f32]) -> Self {
        let length = window.len() as i32;
        let mut an = AnalysisWindow {
            length,
            half: length / 2,
            window,
            response: [0.0; 513],
            silence_first_bin: [0; SILENCE_BANDS],
            silence_bin_count: [0; SILENCE_BANDS],
            silence_norm: [0.0; SILENCE_BANDS],
        };
        let half = length / 2;
        for m in -256i32..=256 {
            let mut s = 0.0f32;
            for i in 0..length {
                s = s + window[i as usize] * COSINE[((m.wrapping_mul(i - half)) as u32 & 0x1fff) as usize];
            }
            an.response[(m + 256) as usize] = s;
        }
        for b in 1..(SILENCE_BANDS as i32 + 1) {
            let centre = (b as u32) as f32 * 16.0;
            let mut s = 0.0f32;
            let mut n = 0i32;
            let mut first = -1i32;
            for i in 0..SPECTRUM_BINS as i32 {
                if b != (i as f32 * 0.0625 + 0.5) as i32 {
                    continue;
                }
                let v = response_at(&an, (i as f32 - centre) * 16.0 + 256.0);
                if first < 0 {
                    first = i;
                }
                s = s + v * v;
                n += 1;
            }
            an.silence_first_bin[(b - 1) as usize] = first as i16;
            an.silence_bin_count[(b - 1) as usize] = n as i16;
            an.silence_norm[(b - 1) as usize] = s;
        }
        an
    }
}

/// Weights of harmonic k (1-based) of grid pitch `pitch` into w; returns the sum of squares plus TINY.
pub fn harmonic_weights(an: &AnalysisWindow, pitch: usize, k: i32, w: &mut [f32; 32]) -> f32 {
    let h = GRID_FIRST_HARMONIC[pitch] as usize + k as usize - 1;
    let n = GRID_BIN_COUNT[h] as i32;
    let mut energy = 0.0f32;
    if n >= 1 {
        let spacing = PITCH_FUNDAMENTAL[pitch] * 512.0;
        let centre = spacing * (k as u32) as f32;
        let first = GRID_FIRST_BIN[h] as i32;
        let p0 = (first as f32 - centre) * 16.0 + 256.0;
        let p_last = p0 + 16.0 * (n - 1) as f32;
        if p0 > 0.0 && p_last < 512.0 {
            let i0 = p0 as i32;
            let fraction = p0 - i0 as f32;
            let mut r = i0 as usize;
            for i in 0..n as usize {
                let v = an.response[r] + fraction * (an.response[r + 1] - an.response[r]);
                w[i] = v;
                energy = energy + v * v;
                r += 16;
            }
        } else {
            for i in 0..n as usize {
                let v = response_at(an, ((first + i as i32) as f32 - centre) * 16.0 + 256.0);
                w[i] = v;
                energy = energy + v * v;
            }
        }
    }
    energy + TINY
}

pub fn harmonic_energies(an: &AnalysisWindow, pitch: usize, count: i32, out: &mut [f32]) {
    let mut w = [0.0f32; 32];
    for k in 1..=count {
        out[(k - 1) as usize] = harmonic_weights(an, pitch, k, &mut w);
    }
}

/// Windowed 512-point spectrum of the samples around center.
pub fn analysis_spectrum(an: &AnalysisWindow, history: &SignalHistory, center: i32, out: &mut Spectrum) {
    let n = an.half;
    let w = an.window;
    let mut re = [0.0f32; 512];
    let mut im = [0.0f32; 512];
    for k in 0..n {
        re[k as usize] = history.sample(center + k) * w[(n + k) as usize];
        re[(512 - n + k) as usize] = history.sample(center - n + k) * w[k as usize];
    }
    fft512(&mut re, &mut im);
    out.re.copy_from_slice(&re[..SPECTRUM_BINS]);
    out.im.copy_from_slice(&im[..SPECTRUM_BINS]);
}

#[inline]
fn explained_energy(an: &AnalysisWindow, s: &Spectrum, j: usize) -> f32 {
    let mut w = [0.0f32; 32];
    let h0 = GRID_FIRST_HARMONIC[j] as usize;
    let count = GRID_FIRST_HARMONIC[j + 1] as usize - h0;
    let spacing = PITCH_FUNDAMENTAL[j] * 512.0;
    let mut explained = 0.0f32;
    for k in 1..=count {
        let h = h0 + k - 1;
        let n = GRID_BIN_COUNT[h] as usize;
        let first = GRID_FIRST_BIN[h] as usize;
        let centre = spacing * (k as u32) as f32;
        let p0 = (first as f32 - centre) * 16.0 + 256.0;
        let mut ar = 0.0f32;
        let mut ai = 0.0f32;
        let mut energy = 0.0f32;
        if n >= 1 && p0 > 0.0 && (p0 + 16.0 * (n - 1) as f32) < 512.0 {
            let i0 = p0 as i32;
            let fraction = p0 - i0 as f32;
            let resp = &an.response[i0 as usize..];
            let re = &s.re[first..first + n];
            let im = &s.im[first..first + n];
            for i in 0..n {
                let r0 = resp[16 * i];
                let r1 = resp[16 * i + 1];
                let v = r0 + fraction * (r1 - r0);
                energy = energy + v * v;
                ar = ar + re[i] * v;
                ai = ai + v * im[i];
            }
            energy = energy + TINY;
        } else {
            energy = harmonic_weights(an, j, k as i32, &mut w);
            for i in 0..n {
                ar = ar + s.re[first + i] * w[i];
                ai = ai + w[i] * s.im[first + i];
            }
        }
        explained = explained + (ar * ar + ai * ai) * (1.0 / energy);
    }
    explained
}

/// Per grid pitch: 1 - explained / total energy. Returns the total energy of the fitted bins (+ TINY).
pub fn harmonic_fit_cost(an: &AnalysisWindow, s: &Spectrum, cost: &mut [f32; PITCH_COUNT]) -> f32 {
    let mut e = 0.0f32;
    for i in 0..FIT_BINS {
        e = e + (s.re[i] * s.re[i] + s.im[i] * s.im[i]);
    }
    let total = e + TINY;
    let inverse = 1.0 / total;
    for j in 0..PITCH_COUNT {
        cost[j] = 1.0 - inverse * explained_energy(an, s, j);
    }
    total
}

/// YIN cumulative-mean-normalised difference (200-sample frames, lags 0..max_lag) at the fractional lags given.
pub fn yin_difference(history: &SignalHistory, center: i32, lags: &[f32; PITCH_COUNT], max_lag: i32, out: &mut [f32; PITCH_COUNT]) {
    let mut difference = [0.0f32; 163];
    let mut normalised = [0.0f32; 161];
    if max_lag >= 0 {
        let base = center + (-(max_lag / 2)) - 100;
        let direct = base >= 0 && base + max_lag + 200 <= HISTORY_SAMPLES as i32;
        if direct {
            let a = &history.samples[base as usize..base as usize + max_lag as usize + 200];
            // 8 lags side by side: every lag keeps its own sum in the original order (bit-exact),
            // but the 8 independent chains run in parallel (SIMD lanes).
            let lags_total = max_lag as usize + 1;
            let mut tau = 0;
            while tau + 8 <= lags_total {
                let mut acc = [0.0f32; 8];
                for i in 0..200 {
                    let x = a[i];
                    let b = &a[tau + i..tau + i + 8];
                    for l in 0..8 {
                        let v = x - b[l];
                        acc[l] = acc[l] + v * v;
                    }
                }
                difference[tau..tau + 8].copy_from_slice(&acc);
                tau += 8;
            }
            while tau < lags_total {
                let b = &a[tau..];
                let mut s = 0.0f32;
                for i in 0..200 {
                    let v = a[i] - b[i];
                    s = s + v * v;
                }
                difference[tau] = s;
                tau += 1;
            }
        } else {
            for tau in 0..=max_lag {
                let mut s = 0.0f32;
                for i in 0..200 {
                    let v = history.sample(base + i) - history.sample(base + tau + i);
                    s = s + v * v;
                }
                difference[tau as usize] = s;
            }
        }
        normalised[0] = 1.0;
        if max_lag != 0 {
            let mut s = 0.0f32;
            for tau in 1..=max_lag as usize {
                s = s + difference[tau];
                normalised[tau] = difference[tau] / (s / (tau as u32) as f32 + TINY);
            }
        }
    } else {
        normalised[0] = 1.0;
    }
    for i in 0..PITCH_COUNT {
        let lag = lags[i];
        let k = lag as i32;
        let v = if max_lag > k {
            let fraction = lag - k as f32;
            normalised[k as usize] + fraction * (normalised[k as usize + 1] - normalised[k as usize])
        } else {
            normalised[max_lag as usize]
        };
        out[i] = v;
    }
}

/// Fits the harmonic_count harmonics of grid pitch `pitch` to the spectrum.
pub fn fit_harmonics(an: &AnalysisWindow, s: &Spectrum, pitch: usize, harmonic_count: i32, fundamental: f32, out: &mut HarmonicFit) {
    *out = HarmonicFit::default();
    let mut band_energy = [0.0f32; 8];
    let mut band_error = [0.0f32; 8];
    out.harmonic_count = harmonic_count;
    if harmonic_count >= 1 {
        let mut h = GRID_FIRST_HARMONIC[pitch] as usize;
        let mut w = [0.0f32; 32];
        for k in 1..=harmonic_count as u32 {
            let n = GRID_BIN_COUNT[h] as usize;
            let weight_energy = harmonic_weights(an, pitch, k as i32, &mut w);
            let gain = 1.0 / weight_energy;
            let mut band = (fundamental * (k as f32 * 16.0)) as i32;
            if band >= 7 {
                band = 7;
            }
            let band = band as usize;
            let (ar, ai, energy);
            if n >= 1 {
                let first = GRID_FIRST_BIN[h] as usize;
                let mut xr = 0.0f32;
                let mut xi = 0.0f32;
                for i in 0..n {
                    xr = xr + s.re[first + i] * w[i];
                    xi = xi + w[i] * s.im[first + i];
                }
                let g = gain;
                xr = xr * g;
                xi = xi * g;
                let mut error = 0.0f32;
                let mut en = 0.0f32;
                for i in 0..n {
                    let r = s.re[first + i];
                    let q = s.im[first + i];
                    let ww = w[i];
                    let e1 = r - xr * ww;
                    let e2 = q - xi * ww;
                    error = error + (e1 * e1 + e2 * e2);
                    en = en + (r * r + q * q);
                }
                band_error[band] = error + band_error[band];
                band_energy[band] = en + band_energy[band];
                out.band_has_data[band] = 1;
                ar = xr;
                ai = xi;
                energy = en;
            } else {
                energy = 0.0;
                ar = gain * energy;
                ai = ar;
            }
            out.log2_amplitude[(k - 1) as usize] = fast_log2(fast_sqrt(ar * ar + ai * ai) + AMPLITUDE_FLOOR);
            let mut norm = weight_energy + MINUS_TINY;
            if norm < TINY {
                norm = TINY;
            }
            out.log2_rms[(k - 1) as usize] = fast_log2(fast_sqrt(energy / norm) + AMPLITUDE_FLOOR);
            h += 1;
        }
    }
    for b in 0..8 {
        out.band_energy[b] = band_energy[b];
        out.band_ratio[b] = if out.band_has_data[b] != 0 { band_error[b] / (band_energy[b] + ENERGY_FLOOR) } else { 0.0 };
    }
}

/// log2 rms amplitudes of the 14 silence bands.
pub fn silence_amplitudes(an: &AnalysisWindow, s: &Spectrum, out: &mut [f32]) {
    for b in 0..SILENCE_BANDS {
        let n = an.silence_bin_count[b] as usize;
        let mut sum = 0.0f32;
        if n >= 1 {
            let first = an.silence_first_bin[b] as usize;
            for k in 0..n {
                sum = sum + (s.re[first + k] * s.re[first + k] + s.im[first + k] * s.im[first + k]);
            }
        }
        out[b] = fast_log2(fast_sqrt(sum / an.silence_norm[b]) + AMPLITUDE_FLOOR);
    }
}
