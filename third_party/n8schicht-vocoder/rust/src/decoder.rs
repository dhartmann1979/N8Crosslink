//! The frame decoder: voice, silence and tone frames, erasures (repeat, mute, comfort noise) and the output stage
//! (high-pass, frame limiter, soft limiter, conversion to 16 bits).
use crate::dec_options::{set_option, Options, SetEffect};
use crate::dec_tables::*;
use crate::dequant::*;
use crate::enhance::{enhance_formants, EnhanceOptions};
use crate::fastmath::*;
use crate::frame::*;
use crate::postfilter::PostFilter;
use crate::synth::*;
use crate::tables::COSINE;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum DecodedKind {
    Voice = 0,
    Silence = 1,
    Tone = 2,
    Erasure = 3,
}

const FIRST_NON_VOICE_PITCH: i32 = 120;
const SILENCE_PITCH: i32 = 124;
const SILENCE_VOICING: i32 = 16;
const FIRST_PULSE_VOICING: i32 = 18;
const PULSE_PAIR_VOICING: i32 = 24;

const ONE_OVER_TWO_PI: f32 = f32::from_bits(0x3e22f983);
const ONE_OVER_160: f32 = f32::from_bits(0x3bcccccd);
const SQRT_HALF: f32 = f32::from_bits(0x3f3504f3);
const SQRT2: f32 = f32::from_bits(0x3fb504f3);
const DB_PER_LOG2: f32 = f32::from_bits(0x4040a8c1);
const LOG2_PER_DB: f32 = f32::from_bits(0x3e2a152d);
const LIMITER_CEILING: f32 = 32766.0;
const FLUSH_BELOW: f32 = f32::from_bits(0x0da24260);
const TONE_LEVEL_LOG2: f32 = f32::from_bits(0x3df1a9fc);
const TONE_SCALE: f32 = 2737.0;
const SAMPLE_RATE: f32 = 8000.0;
const DIAL_TONE_425: f32 = 425.0;

const SINGLE_TONE_FIRST: u32 = 5;
const SINGLE_TONE_LAST: u32 = 122;
const KEYPAD_TONES: u32 = 0x80;
const TONE_SET: u32 = 0x90;
const PROGRESS_350_440: u32 = 0xa0;
const TONE_425: u32 = 0xa1;
const PROGRESS_480_620: u32 = 0xa2;
const PROGRESS_350_490: u32 = 0xa3;

#[derive(Clone, Copy, Default)]
struct Section {
    x1: f32,
    x2: f32,
    y1: f32,
    y2: f32,
}

#[derive(Clone, Copy)]
struct HighPass {
    cutoff: f32,
    b0: f32,
    b1: f32,
    b2: f32,
    a1: f32,
    a2: f32,
    sections: [Section; 2],
}

impl Default for HighPass {
    fn default() -> Self {
        HighPass { cutoff: -1.0, b0: 0.0, b1: 0.0, b2: 0.0, a1: 0.0, a2: 0.0, sections: [Section::default(); 2] }
    }
}

fn enhance_options(o: &Options) -> EnhanceOptions {
    EnhanceOptions {
        mode: o.enhance,
        strength: o.enhance_strength,
        min_weight: o.enhance_min_weight,
        max_weight: o.enhance_max_weight,
        bypass_divisor: o.enhance_bypass_divisor,
        power_high: o.enhance_power_high,
        power_low: o.enhance_power_low,
        split_frequency: o.enhance_split_frequency,
    }
}

#[derive(Clone)]
pub struct Decoder {
    pub options: Options,
    dequant: DequantState,
    synth: SynthState,
    last_good: SynthFrame,
    had_good: bool,
    bad_count: i32,
    muted: bool,
    tone_phase: [u32; 2],
    limiter_gain: f32,
    highpass: HighPass,
    postfilter: PostFilter,
}

impl Default for Decoder {
    fn default() -> Self {
        Self::new()
    }
}

impl Decoder {
    pub fn new() -> Self {
        let mut d = Decoder {
            options: Options::default(),
            dequant: DequantState::default(),
            synth: SynthState::default(),
            last_good: SynthFrame::default(),
            had_good: false,
            bad_count: 0,
            muted: false,
            tone_phase: [0; 2],
            limiter_gain: 1.0,
            highpass: HighPass::default(),
            postfilter: PostFilter::default(),
        };
        d.reset();
        d
    }

    /// Back to the start-of-stream state; the options are kept.
    pub fn reset(&mut self) {
        self.dequant = DequantState::default();
        synth_reset(&mut self.synth, &self.options);
        self.last_good = SynthFrame::default();
        self.had_good = false;
        self.bad_count = 0;
        self.muted = false;
        self.tone_phase = [0; 2];
        self.limiter_gain = 1.0;
        self.highpass = HighPass::default();
        self.postfilter = PostFilter::default();
    }

    /// Sets an option by name; false for an unknown name.
    pub fn set(&mut self, name: &str, value: f64) -> bool {
        match set_option(&mut self.options, name, value) {
            None => false,
            Some(effect) => {
                if effect == SetEffect::ResetSynth {
                    synth_reset(&mut self.synth, &self.options);
                }
                true
            }
        }
    }

    fn conceal(&mut self, buf: &mut [f32; FRAME_SAMPLES]) {
        let n = self.bad_count;
        self.bad_count = n + 1;
        if self.had_good {
            if n >= self.options.repeat_max {
                if !self.muted {
                    let silent = SynthFrame::default();
                    synth_frame(&mut self.synth, &self.options, &silent, buf);
                    self.muted = true;
                    return;
                }
            } else if !self.muted {
                let mut p = self.last_good;
                let count = p.harmonic_count;
                let g = self.options.repeat_gain;
                let start = self.options.repeat_high_start;
                let span = if 0.5 - start > 0.01 { 0.5 - start } else { 0.01 };
                let lift = (if self.options.repeat_high_gain > 0.0 { self.options.repeat_high_gain } else { 1.0 }).ln();
                for k in 0..count.max(0) {
                    let f = (k + 1) as f32 * p.fundamental;
                    let s = if f > start && lift != 0.0 { g * (lift * (f - start) / span).exp() } else { g };
                    p.amplitude[(1 + k) as usize] = p.amplitude[(1 + k) as usize] * s;
                }
                self.last_good = p;
                synth_frame(&mut self.synth, &self.options, &p, buf);
                return;
            }
        }
        synth_comfort_noise(&mut self.synth, self.options.comfort_noise_level, buf);
        self.synth.previous = SynthFrame::default();
        self.muted = true;
    }

    fn tone_or_erasure(&mut self, input: &[u8], buf: &mut [f32; FRAME_SAMPLES]) -> DecodedKind {
        for k in 0..8 {
            if input[k] == 0 {
                self.conceal(buf);
                return DecodedKind::Erasure;
            }
        }
        let mut copies = [0i32; 4];
        for j in 0..4 {
            let mut v = 0u32;
            for k in 0..8 {
                v = input[12 + 8 * j + k] as u32 | (v << 1);
            }
            copies[j] = v as i32;
        }
        let index = copies[0] as u32;
        if !(copies[0] == copies[1] && copies[0] == copies[2] && copies[0] == copies[3]) {
            self.conceal(buf);
            return DecodedKind::Erasure;
        }
        let mut level = (input[9] as u32) << 3 | (input[8] as u32) << 4;
        level |= (input[10] as u32) << 2;
        level |= (input[11] as u32) << 1;
        level |= input[44] as u32;
        self.bad_count = 0;
        self.muted = false;

        let mut silent;
        let mut dual;
        let mut freq_a;
        let mut freq_b;
        if index.wrapping_sub(SINGLE_TONE_FIRST) <= SINGLE_TONE_LAST - SINGLE_TONE_FIRST {
            silent = false;
            dual = false;
            freq_a = index as f32 * 31.25;
            freq_b = 0.0;
        } else if (index & !0xf) == TONE_SET {
            silent = false;
            let pick = TONE_SET_INDEX[(index - TONE_SET) as usize];
            freq_a = TONE_SET_LOW[pick[0]];
            freq_b = TONE_SET_HIGH[pick[1]];
            dual = true;
        } else if (index & !0xf) == KEYPAD_TONES {
            silent = false;
            let i = (index - KEYPAD_TONES) as usize;
            freq_a = KEYPAD_LOW[KEYPAD_LOW_INDEX[i]];
            freq_b = KEYPAD_HIGH[KEYPAD_HIGH_INDEX[i]];
            dual = true;
        } else {
            dual = false;
            silent = true;
            freq_a = 0.0;
            freq_b = 0.0;
            if index == PROGRESS_480_620 {
                silent = false;
                dual = true;
                freq_a = 480.0;
                freq_b = 620.0;
            } else if index == PROGRESS_350_490 {
                silent = false;
                dual = true;
                freq_a = 350.0;
                freq_b = 490.0;
            } else if index == PROGRESS_350_440 {
                silent = false;
                dual = true;
                freq_a = 350.0;
                freq_b = 440.0;
            } else if index == TONE_425 {
                silent = false;
                freq_a = DIAL_TONE_425;
            }
        }
        let scale = self.options.tone_gain;
        let mut a = fast_exp2(level as f32 * TONE_LEVEL_LOG2);
        if silent {
            buf.fill(0.0);
        } else {
            let s = scale * TONE_SCALE;
            a = s * a;
            let a_single = a * SQRT2;
            let inc1 = (((freq_a / SAMPLE_RATE) as f64) * 4294967296.0) as i64;
            let inc2 = (((freq_b / SAMPLE_RATE) as f64) * 4294967296.0) as i64;
            if index == TONE_425 {
                a = a_single;
            }
            let mut ph1 = self.tone_phase[0];
            let mut ph2 = self.tone_phase[1];
            for b in buf.iter_mut() {
                let mut v = COSINE[(ph1.wrapping_add(0x40000) >> 19) as usize];
                if dual {
                    v = v + COSINE[(ph2.wrapping_add(0x40000) >> 19) as usize];
                }
                *b = a * v;
                ph1 = ph1.wrapping_add(inc1 as u32);
                ph2 = ph2.wrapping_add(inc2 as u32);
            }
            self.tone_phase[1] = ph2;
            self.tone_phase[0] = ph1;
        }
        self.dequant = DequantState::default();
        synth_reset(&mut self.synth, &self.options);
        self.had_good = false;
        DecodedKind::Tone
    }

    fn voice(&mut self, params: &FrameParams, silence: bool, buf: &mut [f32; FRAME_SAMPLES]) {
        let o = self.options;
        let voicing = params.fields[FIELD_VOICING];
        let pitch = params.fields[FIELD_PITCH];
        let voiced_share = fast_sqrt(o.mixed_voiced_share);
        let noise_share = fast_sqrt(1.0 - o.mixed_voiced_share);
        let mut p = SynthFrame::default();
        let mut phase = [0.0f32; HARMONIC_SLOTS];
        let mut amp = [0.0f32; FRAME_SAMPLES];
        p.active = 1;
        p.fundamental = params.fundamental;
        let mut count = params.harmonic_count;
        p.harmonic_count = count;
        let decoded_count = count;
        let log2_amp = &params.log2_amplitude;
        if decoded_count >= 1 {
            for k in 0..params.harmonic_count as usize {
                amp[1 + k] = fast_exp2(log2_amp[k]);
            }
            count = params.harmonic_count;
            let taps = o.phase_taps as i64;
            let dispersion = o.phase_dispersion;
            for l in 1..=count as i64 {
                let l1 = l - 1;
                let mut s = 0.0f32;
                if taps >= 1 {
                    let mut m: i64 = 0;
                    let mut nm: i64 = 0;
                    let step: i64 = if o.phase_odd_taps != 0 { 2 } else { 1 };
                    loop {
                        let mut up = 0.0f32;
                        let lo;
                        if count >= (l1 as i32).wrapping_add(m as i32).wrapping_add(2) {
                            up = log2_amp[(l1 + m + 1) as usize];
                            up = up + o.phase_level_offset;
                        }
                        if l1 + nm >= 1 {
                            let mut v = log2_amp[(l1 + nm - 1) as usize];
                            v = v + o.phase_level_offset;
                            lo = v;
                        } else {
                            lo = 0.0;
                        }
                        up = up - lo;
                        up = up * PHASE_TAP_WEIGHT[(m + 1) as usize];
                        s = s + up;
                        m += step;
                        nm -= step;
                        if !(m + 1 <= taps) {
                            break;
                        }
                    }
                }
                s = dispersion * s;
                s = s * ONE_OVER_TWO_PI;
                phase[l as usize] = s;
            }
        }
        enhance_formants(&enhance_options(&o), params.fundamental, params.omega, params.harmonic_count, &mut amp);
        count = params.harmonic_count;
        let mut weights_done = false;
        if o.high_band_tilt != 0.0 {
            if count < 1 {
                weights_done = true;
            } else {
                let mut l: i64 = 1;
                loop {
                    let mut t = (l as u32) as f32 / count as f32;
                    let start = o.high_band_start;
                    t = t - start;
                    let width = 1.0 - start;
                    t = t / width;
                    if t > 0.0 {
                        let a = amp[l as usize];
                        if t > 1.0 {
                            t = 1.0;
                        }
                        t = t * o.high_band_tilt;
                        amp[l as usize] = a * fast_exp2(t);
                    }
                    if !(l < count as i64) {
                        break;
                    }
                    l += 1;
                }
            }
        }
        if !weights_done && count >= 1 {
            let classes = &HARMONIC_CLASS[if silence { 16 } else { (voicing & 0x1f) as usize }];
            let w0 = params.fundamental;
            let gain = o.output_gain;
            for k in 0..count as usize {
                let x = w0 * ((k + 1) as u32) as f32;
                let mut slot = ((x as f64) * 32.0) as i32;
                if slot >= 15 {
                    slot = 15;
                }
                let c = classes[slot as usize];
                p.amplitude[1 + k] = amp[1 + k] * gain;
                let mut weight = 1.0f32;
                // 0 unvoiced, 1 voiced, 2 pulse
                let mut target = 0;
                match c {
                    b'Q' => {
                        if o.pulse_enable != 0 {
                            p.pulse[1 + k] = o.pulse_noise_pulse_weight;
                            weight = o.pulse_noise_noise_weight;
                        }
                    }
                    b'V' => {
                        weight = o.voiced_weight;
                        target = 1;
                    }
                    b'M' => {
                        p.voiced[1 + k] = voiced_share * o.voiced_weight;
                        weight = noise_share;
                    }
                    b'P' => {
                        target = if o.pulse_enable == 0 { 0 } else { 2 };
                    }
                    _ => {}
                }
                match target {
                    1 => p.voiced[1 + k] = weight,
                    2 => p.pulse[1 + k] = weight,
                    _ => p.unvoiced[1 + k] = weight,
                }
            }
            for l in 1..=count as usize {
                p.phase[l] = phase[l];
            }
        }

        p.pulse_count = 0;
        if !silence && voicing >= FIRST_PULSE_VOICING {
            if o.pulse_enable != 0 {
                let window = o.pulse_window;
                let distance;
                if (voicing & 0x7fff_fffe) == PULSE_PAIR_VOICING {
                    let q = pitch / 11;
                    let r = pitch - q * 11;
                    let mut s = o.pulse_pair_first_step * q as f32;
                    s = o.pulse_pair_first_start + s;
                    s = s + 0.5;
                    let pos = s as i32;
                    let mut s2 = o.pulse_pair_second_step * r as f32;
                    s2 = o.pulse_pair_second_start + s2;
                    s2 = s2 + 0.5;
                    let pos2 = s2 as i32;
                    let mut d1 = ((pos as u32).wrapping_sub(160) as i32) as f32;
                    if pos < 160 {
                        d1 = -d1;
                    }
                    let d2 = ((pos2 as u32).wrapping_sub(80) as i32) as f32;
                    d1 = d1 / window;
                    d1 = 1.0 - d1;
                    d1 = d1.max(0.0);
                    p.pulse_gain[0] = d1;
                    p.pulse_position[1] = pos2;
                    distance = if pos2 < 80 { -d2 } else { d2 };
                    p.pulse_count = 2;
                    p.pulse_position[0] = pos;
                } else {
                    let base = if (voicing as u32) < (PULSE_PAIR_VOICING as u32) { o.pulse_position_low } else { o.pulse_position_high };
                    p.pulse_position[0] = (base as u32).wrapping_add(pitch as u32) as i32;
                    let d = ((pitch as u32).wrapping_sub(o.pulse_window_center as u32) as i32) as f32;
                    let below = (pitch as i64) - (o.pulse_window_center as i64) < 0;
                    distance = if below { -d } else { d };
                    p.pulse_count = 1;
                }
                let mut g = distance / window;
                g = 1.0 - g;
                g = g.max(0.0);
                p.pulse_gain[(p.pulse_count - 1) as usize] = g;
            }
        } else if silence && decoded_count >= 1 {
            let g = o.silence_gain;
            for k in 0..decoded_count as usize {
                p.amplitude[1 + k] = p.amplitude[1 + k] * g;
            }
        }
        self.bad_count = 0;
        self.muted = false;
        synth_frame(&mut self.synth, &self.options, &p, buf);
        self.last_good = p;
        self.had_good = true;
    }

    fn output(&mut self, buf: &mut [f32; FRAME_SAMPLES], pcm: &mut [i16]) {
        let o = self.options;
        if o.postfilter > 0.0 {
            self.postfilter.process(buf, o.postfilter);
        }
        let fc = o.highpass_hz;
        let hp = &mut self.highpass;
        if fc > 0.0 {
            if !(hp.cutoff == fc) {
                let mut t = fc * 8192.0;
                t = t / SAMPLE_RATE;
                t = t + 0.5;
                let i = (t as f64) as i32;
                let cos_w = COSINE[((i as u32) & 0x1fff) as usize];
                let mut alpha = COSINE[(((i as u32).wrapping_add(0x1800)) & 0x1fff) as usize];
                alpha = alpha * SQRT_HALF;
                let a0 = alpha + 1.0;
                let one_plus_cos = cos_w + 1.0;
                hp.b1 = -one_plus_cos / a0;
                let mut b0 = one_plus_cos * 0.5;
                let mut a1 = cos_w * -2.0;
                b0 = b0 / a0;
                a1 = a1 / a0;
                hp.b0 = b0;
                hp.b2 = b0;
                hp.a1 = a1;
                hp.a2 = (1.0 - alpha) / a0;
                hp.cutoff = fc;
            }
            let (b0, b1, b2, a1, a2) = (hp.b0, hp.b1, hp.b2, hp.a1, hp.a2);
            for z in hp.sections.iter_mut() {
                for v in buf.iter_mut() {
                    let x = *v;
                    let mut y = x * b0;
                    let p0 = b1 * z.x1;
                    let p1 = b2 * z.x2;
                    y = y + p0;
                    y = y + p1;
                    let q0 = a1 * z.y1;
                    let q1 = a2 * z.y2;
                    y = y - q0;
                    y = y - q1;
                    let old_x1 = z.x1;
                    let old_y1 = z.y1;
                    z.x1 = x;
                    z.x2 = old_x1;
                    z.y1 = if !(y.abs() >= FLUSH_BELOW) { 0.0 } else { y };
                    z.y2 = if !(old_y1.abs() >= FLUSH_BELOW) { 0.0 } else { old_y1 };
                    *v = y;
                }
            }
        }
        if o.frame_limiter != 0 {
            let mut e = 0.0f32;
            for v in buf.iter() {
                let q = v * v;
                e = e + q;
            }
            e = e * ONE_OVER_160;
            let mut db = 0.0f32;
            let mut g = 1.0f32;
            if e > 1.0 {
                db = fast_log2(e) * DB_PER_LOG2;
            }
            let knee = o.frame_limiter_knee_db;
            if db > knee {
                let mut t = db - knee;
                t = t * o.frame_limiter_ratio;
                t = knee + t;
                t = t - db;
                t = t * LOG2_PER_DB;
                g = fast_exp2(t);
            }
            for i in 0..FRAME_SAMPLES as u32 {
                let mut r = (i + 1) as f32 * ONE_OVER_160;
                let g0 = self.limiter_gain;
                let dg = g - g0;
                r = r * dg;
                r = g0 + r;
                buf[i as usize] = buf[i as usize] * r;
            }
            self.limiter_gain = g;
        }
        let t = o.limiter_threshold;
        let on = !(t <= 0.0);
        let headroom = LIMITER_CEILING - t;
        for i in 0..FRAME_SAMPLES {
            let mut x = buf[i];
            let negative = x < 0.0;
            let ax = if negative { -x } else { x };
            if on && !(t >= ax) {
                let mut v = ax - t;
                v = v / headroom;
                let w = v * headroom;
                v = v + 1.0;
                v = w / v;
                v = t + v;
                x = if negative { -v } else { v };
            }
            let high = x >= 32767.0;
            let low = -32768.0 >= x;
            if !high && !low {
                let h = if x >= 0.0 { 0.5 } else { -0.5 };
                pcm[i] = (((x + h) as f64) as i32) as u16 as i16;
            } else {
                pcm[i] = if low && !high { -32768 } else { 32767 };
            }
        }
    }

    /// One 49-bit frame (one bit per byte) to 160 samples.
    pub fn decode_bits(&mut self, input: &[u8], pcm: &mut [i16]) -> DecodedKind {
        let mut bits = [0u8; FRAME_BITS];
        if self.options.rotated_layout == 1 {
            standard_from_rotated(input, &mut bits);
        } else {
            bits.copy_from_slice(&input[..FRAME_BITS]);
        }
        let received = fields_from_bits(&bits);
        let mut buf = [0.0f32; FRAME_SAMPLES];
        let mut params = FrameParams::default();
        let kind;
        let pitch = received[FIELD_PITCH];
        if pitch < FIRST_NON_VOICE_PITCH {
            let mut fields = received;
            if received[FIELD_VOICING] >= FIRST_PULSE_VOICING && self.options.pulse_pitch_index >= 0 {
                fields[FIELD_PITCH] = self.options.pulse_pitch_index;
                dequantize(&mut self.dequant, &fields, Some(&mut params));
                params.fields[FIELD_PITCH] = received[FIELD_PITCH];
            } else {
                dequantize(&mut self.dequant, &fields, Some(&mut params));
            }
            self.voice(&params, false, &mut buf);
            kind = DecodedKind::Voice;
        } else if (received[FIELD_VOICING] & !1) == SILENCE_VOICING {
            let mut fields = received;
            fields[FIELD_PITCH] = SILENCE_PITCH;
            let mode = self.options.silence_predictor;
            if mode == 2 || mode == 3 {
                let saved = self.dequant;
                if mode == 2 {
                    self.dequant = DequantState::default();
                }
                dequantize(&mut self.dequant, &fields, Some(&mut params));
                self.dequant = saved;
            } else {
                if mode == 1 {
                    self.dequant = DequantState::default();
                }
                dequantize(&mut self.dequant, &fields, Some(&mut params));
                if mode == 4 || mode == 1 {
                    self.dequant = DequantState::default();
                }
            }
            params.fields[FIELD_VOICING] = SILENCE_VOICING;
            self.voice(&params, true, &mut buf);
            kind = DecodedKind::Silence;
        } else {
            kind = self.tone_or_erasure(input, &mut buf);
        }
        self.output(&mut buf, pcm);
        kind
    }

    /// One erased frame (nothing received) to 160 samples.
    pub fn decode_erased(&mut self, pcm: &mut [i16]) {
        let mut buf = [0.0f32; FRAME_SAMPLES];
        self.conceal(&mut buf);
        self.output(&mut buf, pcm);
    }
}
