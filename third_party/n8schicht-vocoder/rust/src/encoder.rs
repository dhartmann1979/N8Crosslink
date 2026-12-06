//! The encoder: 160 input samples in, the nine fields of one frame out, two frames behind the input.
use crate::analysis::*;
use crate::consts::*;
use crate::dequant::*;
use crate::enc_options::EncoderOptions;
use crate::enc_tables::*;
use crate::enhance::shape_log2;
use crate::fastmath::*;
use crate::frame::*;
use crate::pitch::*;
use crate::shape::*;
use crate::tables::*;

pub const ENCODER_DELAY: i64 = 2;
const ALL_UNVOICED: i32 = 16;
const TONE_PITCH: i32 = 124;
const TONE_HARMONICS: i32 = 14;
const ANALYSIS_CENTER: i32 = 944;
const NEW_SAMPLES: usize = HISTORY_SAMPLES - FRAME_SAMPLES;
const YIN_MAX_LAG: i32 = 126;
const RESCORE_BANDS: usize = 18;
const PITCH_OFFSET_LOW: i32 = -781;
const PITCH_OFFSET_HIGH: i32 = 3372;
const AMPLITUDE_OFFSET_LOW: i32 = -864;
const AMPLITUDE_OFFSET_HIGH: i32 = 3455;

#[inline]
fn is_voiced(voicing: i32) -> bool {
    voicing < ALL_UNVOICED
}

#[inline]
fn clamp_int(v: i32, low: i32, high: i32) -> i32 {
    if v < low {
        low
    } else if v > high {
        high
    } else {
        v
    }
}

#[inline]
fn silent_voicing_index(o: &EncoderOptions) -> i32 {
    clamp_int(o.silent_voicing_index as i32, 0, 31)
}

#[inline]
fn fundamental_of(pitch: usize) -> f32 {
    PITCH_FUNDAMENTAL[pitch]
}

#[inline]
fn harmonics_of(pitch: usize) -> i32 {
    PITCH_HARMONIC_COUNT[pitch]
}

#[derive(Clone, Copy)]
struct HighPass {
    b0: f32,
    b1: f32,
    b2: f32,
    a1: f32,
    a2: f32,
    x1: f32,
    x2: f32,
    y1: f32,
    y2: f32,
    designed_hz: f32,
}

impl Default for HighPass {
    fn default() -> Self {
        HighPass { b0: 0.0, b1: 0.0, b2: 0.0, a1: 0.0, a2: 0.0, x1: 0.0, x2: 0.0, y1: 0.0, y2: 0.0, designed_hz: -1.0 }
    }
}

#[derive(Clone, Copy)]
struct RescoreInput {
    enabled: i32,
    band: [i32; MAX_FIT_HARMONICS],
    weight: [f32; MAX_FIT_HARMONICS],
    band_energy: [f32; 18],
}

impl Default for RescoreInput {
    fn default() -> Self {
        RescoreInput { enabled: 0, band: [0; MAX_FIT_HARMONICS], weight: [0.0; MAX_FIT_HARMONICS], band_energy: [0.0; 18] }
    }
}

#[derive(Clone)]
pub struct Encoder {
    pub options: EncoderOptions,
    pub transitions_dirty: bool,
    inverse_fundamental: [f32; PITCH_COUNT],
    log2_fundamental: [f32; PITCH_COUNT],
    log2_ratio_to_lowest: [f32; PITCH_COUNT],
    octave_below: [i32; PITCH_COUNT],
    transition: [f32; PITCH_COUNT],
    long_window: AnalysisWindow,
    short_window: AnalysisWindow,
    shape_basis: ShapeBasis,
    history: Box<SignalHistory>,
    tracker: PitchTracker,
    noise_floor_db: f32,
    gate_hang: i32,
    predictor: DequantState,
    lookahead_gain: [f32; 2],
    lookahead_count: i32,
    previous_amplitudes: [f32; MAX_FIT_HARMONICS],
    previous_fundamental: f32,
    previous_harmonic_count: i32,
    have_previous: i32,
    previous_voicing: i32,
    after_silence: i32,
    low_band: i32,
    previous_unvoiced: i32,
    highpass: HighPass,
    features: [[f32; NET_USED_FEATURES]; NET_FRAMES],
    net_output: [f32; NET_OUTPUTS],
    fit_cost: [f32; PITCH_COUNT],
    yin_cost: [f32; PITCH_COUNT],
    pitch_cost: [f32; PITCH_COUNT],
}

impl Default for Encoder {
    fn default() -> Self {
        Self::new()
    }
}

impl Encoder {
    pub fn new() -> Self {
        let mut e = Encoder {
            options: EncoderOptions::default(),
            transitions_dirty: true,
            inverse_fundamental: [0.0; PITCH_COUNT],
            log2_fundamental: [0.0; PITCH_COUNT],
            log2_ratio_to_lowest: [0.0; PITCH_COUNT],
            octave_below: [0; PITCH_COUNT],
            transition: [0.0; PITCH_COUNT],
            long_window: AnalysisWindow::new(&LONG_WINDOW),
            short_window: AnalysisWindow::new(&SHORT_WINDOW),
            shape_basis: ShapeBasis::default(),
            history: Box::default(),
            tracker: PitchTracker::default(),
            noise_floor_db: 0.0,
            gate_hang: 0,
            predictor: DequantState::default(),
            lookahead_gain: [0.0; 2],
            lookahead_count: 0,
            previous_amplitudes: [0.0; MAX_FIT_HARMONICS],
            previous_fundamental: 0.0,
            previous_harmonic_count: 0,
            have_previous: 0,
            previous_voicing: -1,
            after_silence: 0,
            low_band: 0,
            previous_unvoiced: 1,
            highpass: HighPass::default(),
            features: [[0.0; NET_USED_FEATURES]; NET_FRAMES],
            net_output: [0.0; NET_OUTPUTS],
            fit_cost: [0.0; PITCH_COUNT],
            yin_cost: [0.0; PITCH_COUNT],
            pitch_cost: [0.0; PITCH_COUNT],
        };
        for i in 0..PITCH_COUNT {
            let f0 = fundamental_of(i);
            e.inverse_fundamental[i] = 1.0 / f0;
            e.log2_fundamental[i] = fast_log2(f0);
        }
        for i in 0..PITCH_COUNT {
            e.log2_ratio_to_lowest[i] = e.log2_fundamental[0] - e.log2_fundamental[i];
        }
        for i in 0..PITCH_COUNT {
            let t = e.log2_fundamental[i] + -1.0;
            let mut best = -1i32;
            let mut m = OCTAVE_MATCH;
            for k in 0..PITCH_COUNT {
                let mut d = e.log2_fundamental[k] - t;
                d = if d < 0.0 { -d } else { d };
                if d < m {
                    best = k as i32;
                    m = d;
                }
            }
            e.octave_below[i] = best;
        }
        e.reset();
        e
    }

    /// Back to the start-of-stream state (the options keep their values).
    pub fn reset(&mut self) {
        *self.history = SignalHistory::default();
        self.tracker.reset(PITCH_COUNT as i32, ENCODER_DELAY as i32);
        self.noise_floor_db = 0.0;
        self.gate_hang = 0;
        self.predictor = DequantState::default();
        self.lookahead_gain = [0.0; 2];
        self.lookahead_count = 0;
        self.previous_amplitudes = [0.0; MAX_FIT_HARMONICS];
        self.previous_fundamental = INITIAL_PREVIOUS_FUNDAMENTAL;
        self.previous_harmonic_count = 0;
        self.have_previous = 0;
        self.previous_voicing = -1;
        self.after_silence = 0;
        self.low_band = 0;
        self.previous_unvoiced = 1;
        self.highpass = HighPass::default();
        self.features = [[0.0; NET_USED_FEATURES]; NET_FRAMES];
        self.net_output = [0.0; NET_OUTPUTS];
        self.transitions_dirty = true;
    }

    fn update_gate(&mut self, level: f32) -> bool {
        let o = &self.options;
        let mut floor = self.noise_floor_db;
        let mut up = level - floor;
        up = if up < 0.0 { 0.0 } else { up };
        floor = floor + o.floor_rise * up;
        floor = floor + FLOOR_CREEP;
        floor = if level < floor { level } else { floor };
        self.noise_floor_db = floor;
        if level > o.gate_level_db && level > floor + o.gate_above_floor_db {
            self.gate_hang = o.gate_hang_frames as i32;
            return false;
        }
        let h = self.gate_hang;
        if h < 1 {
            return true;
        }
        self.gate_hang = h - 1;
        false
    }

    fn init_floor(&mut self) {
        let mut s0 = self.history.slots[0].level_db;
        self.noise_floor_db = s0;
        for j in 1..3 {
            let s1 = self.history.slots[j].level_db;
            if s1 < s0 {
                self.noise_floor_db = s1;
                s0 = s1;
            }
        }
    }

    fn harmonic_amplitudes(&self, fit: &HarmonicFit, flags: &[u8], n: i32, out: &mut [f32], fundamental: f32) {
        if n < 1 {
            return;
        }
        let o = &self.options;
        let f32_ = fundamental * 32.0;
        for k in 0..n as usize {
            let hz = (fundamental * ((k + 1) as u32) as f32) * 8000.0;
            let t = hz * HZ_TO_VOICING_BAND;
            let v;
            let mut s;
            if flags[k] != 0 {
                v = if t <= 0.0 {
                    o.voiced_band_offset[0]
                } else if t >= 8.0 {
                    o.voiced_band_offset[8]
                } else {
                    let i = t as i32 as usize;
                    let fraction = t - (t as i32) as f32;
                    let a0 = o.voiced_band_offset[i];
                    let a1 = o.voiced_band_offset[i + 1];
                    a0 + fraction * (a1 - a0)
                };
                let q = fit.log2_amplitude[k];
                let r = q + o.voiced_amplitude_blend * (fit.log2_rms[k] - q);
                s = (o.voiced_offset + r) + v;
            } else {
                v = if t <= 0.0 {
                    o.unvoiced_band_offset[0]
                } else if t >= 8.0 {
                    o.unvoiced_band_offset[8]
                } else {
                    let i = t as i32 as usize;
                    let fraction = t - (t as i32) as f32;
                    let a0 = o.unvoiced_band_offset[i];
                    let a1 = o.unvoiced_band_offset[i + 1];
                    a0 + fraction * (a1 - a0)
                };
                s = (fit.log2_rms[k] + o.unvoiced_offset) + v;
                s = s + o.unvoiced_pitch_slope * fast_log2(f32_);
            }
            out[k] = s;
            let fc = o.highpass_hz;
            let comp = o.highpass_compensation;
            if fc > 0.0 && comp > 0.0 && hz >= o.highpass_compensation_from_hz {
                let r = hz / fc;
                let r4 = r * (r * (r * r));
                let c = comp * -0.5;
                let mut q = r4 / (r4 + 1.0);
                q = q + COMPENSATION_FLOOR;
                out[k] = s + c * fast_log2(q);
            }
        }
    }

    fn choose_voicing(&self, fit: &HarmonicFit, code_count: usize, pitch: usize, fit_cost: f32) -> i32 {
        let o = &self.options;
        let previous = self.previous_voicing;
        let mut row = 0usize;
        while row < 8 {
            if (pitch as i32) < VOICING_ROW_START[row + 1] {
                break;
            }
            row += 1;
        }
        let mut sum = 0.0f32;
        for i in 0..8 {
            sum = sum + fit.band_energy[i];
        }
        let pitch_index = pitch as f32;
        let total = sum + ENERGY_FLOOR;
        let base = &VOICING_THRESHOLD_BASE[8 * row..8 * row + 8];
        let slope = &VOICING_THRESHOLD_SLOPE[8 * row..8 * row + 8];
        let mut voiced_cost = [0.0f32; 8];
        let mut unvoiced_cost = [0.0f32; 8];
        let mut weight = [0.0f32; 8];
        for k in 0..8usize {
            let fk = (k as u32) as f32;
            let mut t = if o.voicing_table > 0.0 {
                o.voicing_table_offset + (base[k] + fit_cost * slope[k])
            } else {
                o.voicing_threshold + ((fk + -3.5) * o.voicing_threshold_slope) * TWO_SEVENTHS
            };
            let strength = o.low_pitch_voicing_strength;
            if strength > 0.0 && fit_cost < o.low_pitch_voicing_fit && o.low_pitch_voicing_index > pitch_index {
                let d = strength * (o.low_pitch_voicing_fit - fit_cost);
                t = t + (fk * ONE_SEVENTH) * d;
            }
            let has_data = fit.band_has_data[k] != 0;
            let v = if has_data { fit.band_ratio[k] } else { t };
            voiced_cost[k] = if v > t { (v - t) + VOICING_COST_FLOOR } else { VOICING_COST_FLOOR };
            unvoiced_cost[k] = if t > v { t - v } else { 0.0 };
            let mut w = 0.0f32;
            if has_data {
                if k == 0 && self.low_band != 0 && o.low_band_ignore_first > 0.0 {
                    w = 0.0;
                } else {
                    let exponent = o.voicing_band_weight_exponent;
                    w = 1.0;
                    if !(exponent == 0.0) {
                        let r = fit.band_energy[k] / total;
                        w = 0.0;
                        if r > 0.0 {
                            w = fast_exp2(exponent * fast_log2(r));
                        }
                    }
                }
            }
            weight[k] = w;
        }
        let mut weight_sum = 0.0f32;
        for k in 0..8 {
            weight_sum = weight_sum + weight[k];
        }
        if weight_sum <= 0.0 && code_count >= 17 {
            return ALL_UNVOICED;
        }
        let mut best = HUGE;
        let mut result = 0i32;
        for i in 0..code_count {
            let c = &VOICING_CODEBOOK[i];
            let mut acc = 0.0f32;
            for b in 0..8 {
                acc = acc + (if c[b] == 0 { unvoiced_cost[b] } else { voiced_cost[b] }) * weight[b];
            }
            let penalty = o.voicing_hysteresis;
            if previous >= 0 && penalty > 0.0 {
                let p = &VOICING_CODEBOOK[previous as usize];
                for b in 0..8 {
                    acc = if c[b] == p[b] { acc } else { penalty + acc };
                }
            }
            if acc < best {
                best = acc;
                result = i as i32;
            }
        }
        result
    }

    fn band_energies(&self, out: &mut RescoreInput, amps: &[f32], n: i32, flags: Option<&[u8]>, weights: &[f32], slot: &AnalysisSlot, fundamental: f32) {
        let o = &self.options;
        out.band_energy = [0.0; 18];
        let edge = &RESCORE_BAND_EDGE;
        for k in 0..n.max(0) as usize {
            let offset = if flags.map(|f| f[k] != 0).unwrap_or(false) { o.voiced_offset } else { o.unvoiced_offset };
            let hz = (fundamental * ((k + 1) as u32) as f32) * 8000.0;
            let mut j = 0usize;
            while j < 17 {
                if !(hz >= edge[j + 1]) {
                    break;
                }
                j += 1;
            }
            out.band[k] = j as i32;
            out.weight[k] = weights[k] * fast_exp2(offset * -2.0);
            if o.rescore_from_spectrum == 0.0 {
                let b = out.band_energy[j];
                let g = fast_exp2(amps[k] + amps[k]);
                out.band_energy[j] = b + g * out.weight[k];
            }
        }
        if !(o.rescore_from_spectrum == 0.0) {
            let s = &slot.amplitude_spectrum;
            for i in 1..SPECTRUM_BINS {
                let hz = (i as u32) as f32 * 15.625;
                let mut j = 0usize;
                while j < 17 {
                    if !(hz >= edge[j + 1]) {
                        break;
                    }
                    j += 1;
                }
                let mut b = out.band_energy[j];
                b = b + s.re[i] * s.re[i];
                b = b + s.im[i] * s.im[i];
                out.band_energy[j] = b;
            }
        }
    }

    fn quantize(&mut self, pitch_field: i32, voicing_field: i32, amps: &[f32], l: i32, rescore: Option<&RescoreInput>, fields: &mut FrameFields) {
        let o = self.options;
        let lu = l.max(0) as usize;
        let mut prediction = [0.0f32; MAX_FIT_HARMONICS];
        let mut target = [0.0f32; MAX_FIT_HARMONICS];
        let mut weight = [0.0f32; MAX_FIT_HARMONICS];
        let mut recon = [0.0f32; MAX_FIT_HARMONICS];
        let mut decoded = [0.0f32; MAX_FIT_HARMONICS];
        let mut enhanced = [0.0f32; MAX_FIT_HARMONICS + 2];
        let mut coef = [0.0f32; BASIS_ROWS];
        let mut list = [ShapeCandidate::default(); MAX_SHAPE_RESULTS];
        let mut frame = FrameParams::default();
        dequant_predict(&self.predictor, l, &mut prediction);

        let mut sum = 0.0f32;
        let mut sum_prediction = 0.0f32;
        let mut peak = VERY_NEGATIVE;
        for i in 0..lu {
            sum = sum + amps[i];
            sum_prediction = sum_prediction + prediction[i];
            if amps[i] > peak {
                peak = amps[i];
            }
        }
        let reciprocal = RECIPROCAL_COUNT[lu];
        let mean = sum * reciprocal;
        let bias = HALF_LOG2_COUNT[lu];
        let gain_target = mean + bias;
        *fields = [0; FIELD_COUNT];
        fields[FIELD_PITCH] = pitch_field;
        fields[FIELD_VOICING] = voicing_field;
        fields[FIELD_GAIN] = 0;

        let gain_bias = o.gain_bias;
        let gain_count = GAIN_COUNT as i32;
        let gain = &GAIN_CODEBOOK;
        let state_gain = self.predictor.log2_gain;
        let mut chosen_gain = 0i32;
        {
            let w = GAIN_WEIGHT;
            let p = PREVIOUS_GAIN_WEIGHT * state_gain;
            let mut best = HUGE;
            for k in 0..gain_count {
                let mut v = (((w * gain[k as usize]) + p) - gain_target) - gain_bias;
                v = if v < 0.0 { -v } else { v };
                if v < best {
                    fields[FIELD_GAIN] = k;
                    chosen_gain = k;
                    best = v;
                }
            }
        }
        let lookahead_weight = o.gain_lookahead_weight;
        let lookahead = self.lookahead_count;
        if lookahead_weight > 0.0 && lookahead >= 1 {
            let mut best = HUGE;
            let mut g = chosen_gain - 3;
            let high = chosen_gain + 3;
            loop {
                if g >= 0 && g < gain_count {
                    let w = GAIN_WEIGHT;
                    let pw = PREVIOUS_GAIN_WEIGHT;
                    let mut level = (w * gain[g as usize]) + (pw * state_gain);
                    let mut c = (level - gain_target) - gain_bias;
                    c = c * c;
                    for m in 0..lookahead as usize {
                        let carried = pw * level;
                        let next_target = self.lookahead_gain[m];
                        let mut nearest = HUGE;
                        for k in 0..gain_count as usize {
                            let candidate = carried + (w * gain[k]);
                            let mut d = (candidate - next_target) - gain_bias;
                            d = if d < 0.0 { -d } else { d };
                            if d < nearest {
                                nearest = d;
                                level = candidate;
                            }
                        }
                        c = c + (nearest * (lookahead_weight * nearest));
                    }
                    if c < best {
                        best = c;
                        chosen_gain = g;
                    }
                }
                if !(g < high) {
                    break;
                }
                g += 1;
            }
            fields[FIELD_GAIN] = chosen_gain;
        }

        let mean_prediction = sum_prediction * reciprocal;
        if l >= 1 {
            let fl = (l as u32) as f32;
            let mut weight_sum = 0.0f32;
            for i in 0..lu {
                let a = amps[i];
                target[i] = (a - mean) - (prediction[i] - mean_prediction);
                let mut w = 1.0f32;
                if o.shape_weight_exponent > 0.0 {
                    w = fast_exp2((a - peak) * o.shape_weight_exponent);
                }
                weight[i] = w;
                let high = o.shape_high_weight;
                if high != 0.0 {
                    let r = ((i + 1) as u32) as f32 / fl;
                    if r > HIGH_SHAPE_START {
                        w = w * fast_exp2(((r + MINUS_HIGH_SHAPE_START) * high) * HIGH_SHAPE_SCALE);
                        weight[i] = w;
                    }
                }
                weight_sum = weight_sum + w;
            }
            let scale = if weight_sum != 0.0 { fl / weight_sum } else { 1.0 };
            for i in 0..lu {
                weight[i] = scale * weight[i];
            }
        }

        let mut candidates = 1i32;
        if let Some(r) = rescore {
            let v = o.rescore_candidates as i32;
            if v >= 1 && r.enabled != 0 {
                candidates = v;
            }
        }
        if (candidates as u32) >= 16 {
            candidates = 16;
        }
        let beam = o.shape_search_beam as i32;
        let results = search_shape(&mut self.shape_basis, l, &target, &weight, beam, beam, &mut list, candidates as usize);
        fields[FIELD_SHAPE_LOW] = if results >= 1 { list[0].low } else { 0 };
        fields[FIELD_SHAPE_HIGH] = if results >= 1 { list[0].high } else { 0 };
        for b in 0..4 {
            fields[FIELD_DETAIL1 + b] = if results >= 1 { list[0].detail[b] } else { 0 };
        }

        if let Some(rescore) = rescore {
            if rescore.enabled != 0 && results >= 1 {
                let rows = self.shape_basis.rows(l);
                let mut span = o.rescore_gain_span as i32;
                span = if span < gain_count { span } else { gain_count };
                let center = fields[FIELD_GAIN];
                let denominator = list[0].distortion + RESCORE_DISTANCE_FLOOR;
                let mut best = HUGE;
                let mut best_gain = center;
                let mut best_candidate = 0usize;
                let reference = &rescore.band_energy;
                for c in 0..results {
                    let candidate = &list[c];
                    let low = &SHAPE_LOW[candidate.low as usize];
                    let high = &SHAPE_HIGH[candidate.high as usize];
                    coef[..3].copy_from_slice(low);
                    coef[3..7].copy_from_slice(high);
                    for b in 0..4 {
                        let detail = detail_row(b, candidate.detail[b] as usize);
                        coef[7 + 4 * b..7 + 4 * b + 4].copy_from_slice(detail);
                    }
                    for v in recon[..lu].iter_mut() {
                        *v = 0.0;
                    }
                    for r in 0..BASIS_ROWS {
                        for i in 0..lu {
                            recon[i] = recon[i] + coef[r] * rows[r * lu + i];
                        }
                    }
                    let mut error = 0.0f32;
                    for i in 0..lu {
                        let d = target[i] - recon[i];
                        error = error + d * (weight[i] * d);
                    }
                    if span < 0 {
                        continue;
                    }
                    let normalised_error = error / denominator;
                    let mut g = center - span;
                    let high_g = center + span;
                    loop {
                        if g >= 0 && g < gain_count {
                            let level = (GAIN_WEIGHT * gain[g as usize]) + (PREVIOUS_GAIN_WEIGHT * state_gain);
                            for i in 0..lu {
                                decoded[i] = (level - bias) + (recon[i] + (prediction[i] - mean_prediction));
                            }
                            let gain_error = (level - gain_target) - gain_bias;
                            let score;
                            if o.rescore_enhanced > 0.0 {
                                frame.harmonic_count = l;
                                let f = if pitch_field <= 119 { PITCH_FUNDAMENTAL[pitch_field as usize] } else { TONE_FUNDAMENTAL };
                                frame.fundamental = f;
                                frame.omega = f * TWO_PI;
                                frame.log2_amplitude[..lu].copy_from_slice(&decoded[..lu]);
                                shape_log2(&frame, o.rescore_enhanced > 1.5, &mut enhanced);
                                let mut s = 0.0f32;
                                if l > 0 {
                                    let a6 = o.gain_bias;
                                    let a7 = o.rescore_enhanced_offset;
                                    for i in 0..lu {
                                        let d = enhanced[1 + i] - ((amps[i] + a6) + a7);
                                        s = s + d * (weight[i] * d);
                                    }
                                }
                                score = (reciprocal * s) + (gain_error * (gain_error * o.rescore_gain_weight));
                            } else {
                                let mut histogram = [0.0f32; RESCORE_BANDS];
                                for i in 0..lu {
                                    let band = rescore.band[i] as usize;
                                    let h = histogram[band];
                                    let d = decoded[i] - o.gain_bias;
                                    let v = fast_exp2(d + d) * rescore.weight[i];
                                    histogram[band] = h + v;
                                }
                                let mut top = 0.0f32;
                                for b in 0..RESCORE_BANDS {
                                    if reference[b] > top {
                                        top = reference[b];
                                    }
                                }
                                let floor = (top * fast_exp2(-o.rescore_floor)) + RESCORE_BAND_FLOOR;
                                let total = top + floor;
                                let mut acc = 0.0f32;
                                for b in 0..RESCORE_BANDS {
                                    if reference[b] <= 0.0 && histogram[b] <= 0.0 {
                                        continue;
                                    }
                                    let coded = fast_log2(floor + histogram[b]);
                                    let wanted = fast_log2(floor + reference[b]);
                                    let mut w = 1.0f32;
                                    if o.rescore_weight_exponent > 0.0 {
                                        w = fast_exp2(o.rescore_weight_exponent * fast_log2((floor + reference[b]) / total));
                                    }
                                    let dl = coded - wanted;
                                    let mut wf = 1.0f32;
                                    if dl > 0.0 {
                                        wf = o.rescore_asymmetry;
                                    }
                                    acc = acc + ((dl * (dl * w)) * wf);
                                }
                                score = (acc + (normalised_error * o.rescore_shape_mix)) + (gain_error * (gain_error * o.rescore_gain_weight));
                            }
                            if score < best {
                                best_gain = g;
                                best_candidate = c;
                                best = score;
                            }
                        }
                        if !(g < high_g) {
                            break;
                        }
                        g += 1;
                    }
                }
                let chosen = list[best_candidate];
                fields[FIELD_SHAPE_LOW] = chosen.low;
                fields[FIELD_SHAPE_HIGH] = chosen.high;
                for b in 0..4 {
                    fields[FIELD_DETAIL1 + b] = chosen.detail[b];
                }
                fields[FIELD_GAIN] = best_gain;
            }
        }
        dequantize(&mut self.predictor, fields, None);
    }

    fn filter_input(&mut self, pcm: &[i16]) {
        let corner = self.options.highpass_hz;
        let hp = &mut self.highpass;
        let x = &mut self.history.samples[NEW_SAMPLES..];
        if corner > 0.0 {
            if !(hp.designed_hz == corner) {
                let w8 = ((corner * 8192.0) / 8000.0 + 0.5) as i32;
                let c = COSINE[((w8 as u32) & 0x1fff) as usize];
                let mut alpha = COSINE[(((w8 as u32).wrapping_add(0x1800)) & 0x1fff) as usize];
                alpha = alpha * INV_SQRT2;
                let denominator = alpha + 1.0;
                let one_plus_cos = c + 1.0;
                let half = one_plus_cos * 0.5;
                let minus = -one_plus_cos;
                let a1 = c * -2.0;
                hp.b0 = half / denominator;
                hp.b1 = minus / denominator;
                hp.b2 = half / denominator;
                hp.a1 = a1 / denominator;
                hp.a2 = (1.0 - alpha) / denominator;
                hp.designed_hz = corner;
            }
            for i in 0..FRAME_SAMPLES {
                let input = pcm[i] as f32 * (1.0 / 32768.0);
                let mut y = hp.b0 * input;
                y = y + hp.b1 * hp.x1;
                y = y + hp.b2 * hp.x2;
                y = y - hp.a1 * hp.y1;
                y = y - hp.a2 * hp.y2;
                let x1 = hp.x1;
                let y1 = hp.y1;
                hp.x2 = x1;
                hp.x1 = input;
                hp.y1 = if HIGH_PASS_FLUSH > y.abs() { 0.0 } else { y };
                hp.y2 = if HIGH_PASS_FLUSH > y1.abs() { 0.0 } else { y1 };
                x[i] = y;
            }
        } else {
            for i in 0..FRAME_SAMPLES {
                x[i] = pcm[i] as f32 * (1.0 / 32768.0);
            }
        }
    }

    fn update_transitions(&mut self) {
        let o = &self.options;
        let lf = &self.log2_fundamental;
        let mut step = (lf[0] - lf[PITCH_COUNT - 1]) / (PITCH_COUNT - 1) as f32;
        step = if step < 0.0 { -step } else { step };
        for d in 0..PITCH_COUNT {
            let ad = step * d as f32;
            let s1 = (ad + -1.0) * OCTAVE_JUMP_SCALE;
            let mut octave = 0.0f32;
            let mut jump = 0.0f32;
            if s1.abs() < 3.0 {
                octave = o.octave_jump_cost * fast_exp2(s1 * (s1 * OCTAVE_JUMP_EXPONENT));
            }
            let f = ad - o.pitch_jump_free;
            if f > 0.0 {
                jump = f * o.pitch_jump_cost;
            }
            self.transition[d] = octave + jump;
        }
    }

    fn analyse_frame(&mut self, count: i64) {
        let o = self.options;
        let si = (count % 3) as usize;
        let pitch_offset = clamp_int(o.pitch_window_offset as i32, PITCH_OFFSET_LOW, PITCH_OFFSET_HIGH);
        let amplitude_offset = clamp_int(o.amplitude_window_offset as i32, AMPLITUDE_OFFSET_LOW, AMPLITUDE_OFFSET_HIGH);
        // The writes into the slot happen in this order: with positive offsets the later reads see the earlier writes.
        let mut spectrum = Spectrum::default();
        analysis_spectrum(&self.long_window, &self.history, pitch_offset + ANALYSIS_CENTER, &mut spectrum);
        self.history.slots[si].pitch_spectrum = spectrum;
        analysis_spectrum(&self.short_window, &self.history, amplitude_offset + ANALYSIS_CENTER, &mut spectrum);
        self.history.slots[si].amplitude_spectrum = spectrum;
        self.history.slots[si].peak = 0.0;
        {
            let i0 = amplitude_offset + NEW_SAMPLES as i32;
            let i1 = amplitude_offset + HISTORY_SAMPLES as i32 - 1;
            let mut top = 0.0f32;
            for i in i0..=i1 {
                let mut s = self.history.sample(i);
                if s < 0.0 {
                    s = -s;
                }
                if s > top {
                    self.history.slots[si].peak = s;
                    top = s;
                }
            }
        }
        let energy = harmonic_fit_cost(&self.long_window, &self.history.slots[si].pitch_spectrum, &mut self.fit_cost);
        self.history.slots[si].fit_cost = self.fit_cost;
        self.history.slots[si].level_db = fast_log2(energy + ENERGY_FLOOR) * DB_PER_LOG2;
        yin_difference(&self.history, pitch_offset + ANALYSIS_CENTER, &self.inverse_fundamental, YIN_MAX_LAG, &mut self.yin_cost);
        let mut low_pitch_penalty = o.low_pitch_penalty;
        if o.low_band_threshold_db < 0.0 {
            let s = &self.history.slots[si].pitch_spectrum;
            let mut a = TINY;
            for i in 2..17 {
                a = a + s.re[i] * s.re[i];
                a = a + s.im[i] * s.im[i];
            }
            let mut b = TINY;
            for i in 22..65 {
                b = b + s.re[i] * s.re[i];
                b = b + s.im[i] * s.im[i];
            }
            let t = fast_log2(a / b) * DB_PER_LOG2;
            let low = (t < o.low_band_threshold_db) as i32;
            self.history.slots[si].low_band = low;
            if low != 0 {
                low_pitch_penalty = low_pitch_penalty * o.low_band_penalty_scale;
            }
        }
        if o.onset_db > 0.0 && count >= 2 {
            let d = self.history.slots[si].level_db - self.history.slots[((count + 1) % 3) as usize].level_db;
            if d > o.onset_db {
                low_pitch_penalty = low_pitch_penalty * o.onset_low_pitch_scale;
            }
        }
        for i in 0..PITCH_COUNT {
            self.pitch_cost[i] = (self.fit_cost[i] + self.yin_cost[i] * o.yin_weight) + self.log2_ratio_to_lowest[i] * low_pitch_penalty;
        }
        {
            let mut all = [0.0f32; 305];
            all[..PITCH_COUNT].copy_from_slice(&self.fit_cost);
            all[PITCH_COUNT..2 * PITCH_COUNT].copy_from_slice(&self.yin_cost);
            let s = &self.history.slots[si].pitch_spectrum;
            let mut top = VERY_NEGATIVE;
            for k in 0..64 {
                let mut sum = TINY;
                for j in 0..4 {
                    sum = sum + s.re[4 * k + j] * s.re[4 * k + j];
                    sum = sum + s.im[4 * k + j] * s.im[4 * k + j];
                }
                let v = fast_log2(sum);
                all[2 * PITCH_COUNT + k] = v;
                top = if v > top { v } else { top };
            }
            for k in 0..64 {
                all[2 * PITCH_COUNT + k] = all[2 * PITCH_COUNT + k] - top;
            }
            all[304] = self.history.slots[si].level_db * LEVEL_FEATURE_SCALE;
            let features = &mut self.features[(count % 6) as usize];
            for u in 0..NET_USED_FEATURES {
                features[u] = all[NET_USED_FEATURE[u] as usize];
            }
        }
        if o.pitch_net_weight > 0.0 {
            let mut frames: [Option<&[f32; NET_USED_FEATURES]>; NET_FRAMES] = [None; NET_FRAMES];
            for i in 0..NET_FRAMES {
                let m = count - 5 + i as i64;
                frames[i] = if m < 0 { None } else { Some(&self.features[(m % 6) as usize]) };
            }
            let mut out = [0.0f32; NET_OUTPUTS];
            pitch_net_forward(&frames, &mut out);
            self.net_output = out;
            let w = o.pitch_net_weight;
            for i in 0..PITCH_COUNT {
                self.pitch_cost[i] = self.pitch_cost[i] - self.net_output[i] * w;
            }
        }
        if self.transitions_dirty {
            self.update_transitions();
            self.transitions_dirty = false;
        }
        self.tracker.push(&self.pitch_cost, &self.transition);
        self.history.frame_count = count + 1;
    }

    fn lookahead_target(&mut self, frame: i64, ahead: i32) -> f32 {
        let o = self.options;
        let si = ((ahead as i64 + frame) % 3) as usize;
        let pitch = self.tracker.decide(2 - ahead);
        let level = self.history.slots[si].level_db;
        if (level > o.gate_level_db && level > self.noise_floor_db + o.gate_above_floor_db) || !(ahead >= self.gate_hang) {
            let mut fit = HarmonicFit::default();
            let mut flags = [0u8; MAX_FIT_HARMONICS];
            let mut amps = [0.0f32; MAX_FIT_HARMONICS];
            fit_harmonics(&self.long_window, &self.history.slots[si].pitch_spectrum, pitch, harmonics_of(pitch), fundamental_of(pitch), &mut fit);
            self.low_band = self.history.slots[si].low_band;
            let cost = self.history.slots[si].fit_cost[pitch];
            let mut voicing = self.choose_voicing(&fit, 32, pitch, cost);
            if !is_voiced(voicing) && cost < o.unvoiced_fit_guard {
                voicing = self.choose_voicing(&fit, 16, pitch, cost);
            }
            let f0 = fundamental_of(pitch);
            let n = harmonics_of(pitch);
            fit_harmonics(&self.short_window, &self.history.slots[si].amplitude_spectrum, pitch, harmonics_of(pitch), fundamental_of(pitch), &mut fit);
            let mut s = 0.0f32;
            if n >= 1 {
                voicing_flags(voicing, n, f0, &mut flags);
                self.harmonic_amplitudes(&fit, &flags, n, &mut amps, f0);
                for i in 0..n as usize {
                    s = s + amps[i];
                }
            }
            return s * RECIPROCAL_COUNT[n as usize] + HALF_LOG2_COUNT[n as usize];
        }
        let mut amps = [0.0f32; SILENCE_BANDS];
        silence_amplitudes(&self.short_window, &self.history.slots[si].amplitude_spectrum, &mut amps);
        let mut s = 0.0f32;
        for i in 0..SILENCE_BANDS {
            s = o.silence_offset + (o.unvoiced_offset + (s + amps[i]));
        }
        HALF_LOG2_COUNT[TONE_HARMONICS as usize] + RECIPROCAL_COUNT[TONE_HARMONICS as usize] * s
    }

    /// Encodes 160 samples; returns the fields of the frame two frames back.
    pub fn encode_frame(&mut self, pcm: &[i16]) -> FrameFields {
        let mut fields = [0i32; FIELD_COUNT];
        self.history.samples.copy_within(FRAME_SAMPLES..HISTORY_SAMPLES, 0);
        self.filter_input(pcm);
        let o = self.options;
        let count = self.history.frame_count;
        self.analyse_frame(count);

        let mut amps = [0.0f32; MAX_FIT_HARMONICS];
        let mut flags = [0u8; MAX_FIT_HARMONICS];
        let frame = count - ENCODER_DELAY;
        if frame < 0 {
            self.lookahead_count = 0;
            amps.fill(STARTUP_AMPLITUDE);
            self.quantize(TONE_PITCH, silent_voicing_index(&o), &amps, TONE_HARMONICS, None, &mut fields);
            return fields;
        }
        let mut pitch = self.tracker.decide(2);
        if o.octave_down_tolerance > 0.0 {
            let below = self.octave_below[pitch];
            let divisor = if self.previous_unvoiced == 0 { 1.0 } else { o.octave_down_after_unvoiced };
            if below >= 0 {
                let mut s0 = o.octave_down_tolerance / divisor;
                let cost = &self.history.slots[(frame % 3) as usize].fit_cost;
                let s1 = cost[below as usize];
                s0 = cost[pitch] - s0;
                if !(s1 > s0 || s1.is_nan() || s0.is_nan()) {
                    pitch = below as usize;
                }
            }
        }
        let si = (frame % 3) as usize;
        if o.octave_down_lookback > 0.0 && self.previous_unvoiced != 0 {
            let below = self.octave_below[pitch];
            if below >= 0 {
                let mut lag = 1;
                while lag != -1 {
                    let r = self.tracker.decide(lag);
                    if (self.log2_fundamental[r] - self.log2_fundamental[below as usize]).abs() < OCTAVE_LOOKBACK_TOLERANCE {
                        pitch = below as usize;
                        break;
                    }
                    lag -= 1;
                }
            }
        }
        if frame == 0 {
            self.init_floor();
        }
        let gate = self.update_gate(self.history.slots[si].level_db);
        self.lookahead_count = 0;
        if o.gain_lookahead_weight > 0.0 {
            for ahead in 1..3 {
                self.lookahead_gain[(ahead - 1) as usize] = self.lookahead_target(frame, ahead);
            }
            self.lookahead_count = 2;
        }

        let mut fit = HarmonicFit::default();
        fit_harmonics(&self.long_window, &self.history.slots[si].pitch_spectrum, pitch, harmonics_of(pitch), fundamental_of(pitch), &mut fit);
        self.low_band = self.history.slots[si].low_band;
        let cost = self.history.slots[si].fit_cost[pitch];
        let mut voicing = self.choose_voicing(&fit, 32, pitch, cost);
        if !is_voiced(voicing) && cost < o.unvoiced_fit_guard {
            voicing = self.choose_voicing(&fit, 16, pitch, cost);
        }

        let mut rescore = RescoreInput { enabled: if o.rescore_candidates > 1.0 { 1 } else { 0 }, ..Default::default() };
        if gate && !(o.gated_as_unvoiced > 0.0) {
            silence_amplitudes(&self.short_window, &self.history.slots[si].amplitude_spectrum, &mut amps);
            for a in amps[..SILENCE_BANDS].iter_mut() {
                *a = o.silence_offset + (o.unvoiced_offset + *a);
            }
            self.have_previous = 0;
            if rescore.enabled != 0 {
                let norm = self.short_window.silence_norm;
                let slot = self.history.slots[si];
                self.band_energies(&mut rescore, &amps, SILENCE_BANDS as i32, None, &norm, &slot, TONE_FUNDAMENTAL);
            }
            self.previous_voicing = -1;
            self.after_silence = 1;
            self.previous_unvoiced = 1;
            self.quantize(TONE_PITCH, silent_voicing_index(&o), &amps, TONE_HARMONICS, Some(&rescore), &mut fields);
            return fields;
        }
        if gate {
            voicing = ALL_UNVOICED;
        }
        let after_silence = self.after_silence;
        self.after_silence = 0;
        if after_silence != 0 && o.onset_unvoiced > 0.0 {
            voicing = ALL_UNVOICED;
        }
        if !is_voiced(voicing) {
            let s0 = o.unvoiced_pitch_index;
            let v = s0 as i32;
            if !(s0 < 0.0 || s0.is_nan()) {
                pitch = if v < PITCH_COUNT as i32 { v as usize } else { PITCH_COUNT - 1 };
            }
        }
        let n = harmonics_of(pitch);
        let f0 = fundamental_of(pitch);
        fit_harmonics(&self.short_window, &self.history.slots[si].amplitude_spectrum, pitch, n, f0, &mut fit);
        if n > 0 {
            voicing_flags(voicing, n, f0, &mut flags);
            self.harmonic_amplitudes(&fit, &flags, n, &mut amps, f0);
            if gate {
                for a in amps[..n as usize].iter_mut() {
                    *a = o.gated_offset + *a;
                }
            }
            if after_silence != 0 {
                for a in amps[..n as usize].iter_mut() {
                    *a = o.onset_offset + *a;
                }
            }
        }
        let next_weight = o.smooth_next;
        if !(next_weight == 0.0) || !(o.smooth_previous == 0.0) {
            let previous_weight = if self.have_previous != 0 { o.smooth_previous } else { 0.0 };
            let mut next = [0.0f32; MAX_FIT_HARMONICS];
            if !(next_weight == 0.0) {
                let fi = ((count - 1) % 3) as usize;
                let mut next_fit = HarmonicFit::default();
                fit_harmonics(&self.short_window, &self.history.slots[fi].amplitude_spectrum, pitch, n, f0, &mut next_fit);
                self.harmonic_amplitudes(&next_fit, &flags, n, &mut next, f0);
            }
            if n >= 1 {
                let own = (1.0 - previous_weight) - next_weight;
                let prev = &self.previous_amplitudes;
                for i in 0..n as usize {
                    let mut a = amps[i];
                    let mut s3 = own * a;
                    if !(previous_weight == 0.0) {
                        let mut pos = (f0 * ((i + 1) as u32) as f32) / self.previous_fundamental;
                        pos = pos + -1.0;
                        pos = if pos < 0.0 { 0.0 } else { pos };
                        let pn = self.previous_harmonic_count;
                        let last = (pn - 1) as f32;
                        pos = if pos > last { last } else { pos };
                        let k = pos as i32;
                        let p = if k + 1 < pn {
                            let p0 = prev[k as usize];
                            p0 + (pos - k as f32) * (prev[(k + 1) as usize] - p0)
                        } else {
                            prev[k as usize]
                        };
                        s3 = s3 + previous_weight * p;
                    }
                    if !(next_weight == 0.0) {
                        let b = next[i];
                        a = a - o.smooth_next_margin;
                        a = if b > a { b } else { a };
                        s3 = s3 + next_weight * a;
                    }
                    amps[i] = s3;
                }
            }
        }
        if n >= 1 {
            self.previous_amplitudes[..n as usize].copy_from_slice(&amps[..n as usize]);
        }
        self.previous_fundamental = f0;
        self.previous_harmonic_count = n;
        self.have_previous = 1;
        if n >= 1 && self.history.slots[si].peak >= o.peak_threshold {
            for a in amps[..n as usize].iter_mut() {
                *a = *a - o.peak_reduction;
            }
        }
        if rescore.enabled != 0 {
            let mut energies = [0.0f32; MAX_FIT_HARMONICS];
            harmonic_energies(&self.short_window, pitch, n, &mut energies);
            let slot = self.history.slots[si];
            self.band_energies(&mut rescore, &amps, n, Some(&flags), &energies, &slot, f0);
        }
        let unvoiced = !is_voiced(voicing);
        let keep = if unvoiced {
            if !gate && o.voicing_hold_unvoiced > 0.0 {
                voicing
            } else {
                -1
            }
        } else if gate {
            -1
        } else {
            voicing
        };
        self.previous_voicing = keep;
        self.previous_unvoiced = if gate || unvoiced { 1 } else { 0 };
        self.quantize(pitch as i32, voicing, &amps, n, Some(&rescore), &mut fields);
        fields
    }
}

fn voicing_flags(voicing: i32, n: i32, fundamental: f32, flags: &mut [u8]) {
    let row = &VOICING_CODEBOOK[voicing as usize];
    for i in 0..n as usize {
        let v = ((i + 1) as u32) as f32 * 16.0;
        let mut b = (fundamental * v) as i32;
        if b >= 7 {
            b = 7;
        }
        flags[i] = row[b as usize] as u8;
    }
}
