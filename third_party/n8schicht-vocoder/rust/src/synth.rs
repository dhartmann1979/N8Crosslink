//! The synthesiser: harmonic oscillators, noise from inverse FFTs, pulses and a 160-sample overlap-add. Each frame
//! interpolates from the previous frame's parameters to the current one's.
use crate::dec_options::Options;
use crate::fastmath::*;
use crate::fft::fft512;
use crate::tables::COSINE as COS;

pub const FRAME_SAMPLES: usize = 160;
pub const HARMONIC_SLOTS: usize = 58;

const ONE_OVER_160: f32 = f32::from_bits(0x3bcccccd);
const ONE_OVER_TWO_PI: f32 = f32::from_bits(0x3e22f983);
const LOG_FLOOR: f32 = f32::from_bits(0x358637bd);
const LN2: f32 = f32::from_bits(0x3f317218);
const LOG2_E: f32 = f32::from_bits(0x3fb8aa3b);
const WHITE_NOISE_SCALE: f32 = f32::from_bits(0x3e8c378c);
const SQRT3: f32 = f32::from_bits(0x3fddb3d7);
const FLUSH_BELOW: f32 = 1.0000000031710769e-30;
const SEED_OFFSET: u32 = 0x51c0de01;

#[derive(Clone, Copy)]
pub struct SynthFrame {
    pub active: i32,
    pub fundamental: f32,
    pub harmonic_count: i32,
    pub amplitude: [f32; HARMONIC_SLOTS],
    pub voiced: [f32; HARMONIC_SLOTS],
    pub unvoiced: [f32; HARMONIC_SLOTS],
    pub pulse: [f32; HARMONIC_SLOTS],
    pub phase: [f32; HARMONIC_SLOTS],
    pub pulse_count: i32,
    pub pulse_position: [i32; 2],
    pub pulse_gain: [f32; 2],
}

impl Default for SynthFrame {
    fn default() -> Self {
        SynthFrame {
            active: 0,
            fundamental: 0.0,
            harmonic_count: 0,
            amplitude: [0.0; HARMONIC_SLOTS],
            voiced: [0.0; HARMONIC_SLOTS],
            unvoiced: [0.0; HARMONIC_SLOTS],
            pulse: [0.0; HARMONIC_SLOTS],
            phase: [0.0; HARMONIC_SLOTS],
            pulse_count: 0,
            pulse_position: [0; 2],
            pulse_gain: [0.0; 2],
        }
    }
}

#[derive(Clone)]
pub struct SynthState {
    pub previous: SynthFrame,
    pub harmonic_phase: [u64; HARMONIC_SLOTS],
    pub fundamental_phase: u64,
    pub noise_phase: [u32; 63],
    pub overlap: [f32; 2 * FRAME_SAMPLES],
    pub random: u32,
    pub window320: [f32; 320],
    pub window80: [f32; 80],
}

impl Default for SynthState {
    fn default() -> Self {
        SynthState {
            previous: SynthFrame::default(),
            harmonic_phase: [0; HARMONIC_SLOTS],
            fundamental_phase: 0,
            noise_phase: [0; 63],
            overlap: [0.0; 2 * FRAME_SAMPLES],
            random: 0,
            window320: [0.0; 320],
            window80: [0.0; 80],
        }
    }
}

#[inline]
fn next_random(x: u32) -> u32 {
    x.wrapping_mul(1664525).wrapping_add(1013904223)
}

#[inline]
fn to_fixed64(x: f32, bits: u32) -> i64 {
    ((x as f64) * ((1u64 << bits) as f64)) as i64
}

#[inline]
fn phase_increment(fundamental: f32) -> u64 {
    (to_fixed64(fundamental, 32) as u64) << 32
}

#[inline]
fn multiply_high(a: i64, b: i64) -> i64 {
    (((a as i128) * (b as i128)) >> 64) as i64
}

#[inline]
fn clamp01(v: f32) -> f32 {
    let v = if !(v >= 0.0) { 0.0 } else { v };
    if v > 1.0 {
        1.0
    } else {
        v
    }
}

/// cos(2 pi x), x in cycles, linearly interpolated in the cosine table.
#[inline]
pub fn cosine_interpolated(x: f32) -> f32 {
    let s = x * 8192.0;
    let i = to_fixed64(x, 13) - (s < 0.0) as i64;
    let fraction = s - i as f32;
    let t0 = COS[((i as u64) & 0x1fff) as usize];
    let t1 = COS[(((i as u32).wrapping_add(1)) & 0x1fff) as usize];
    t0 + fraction * (t1 - t0)
}

fn noise_bins(options: &Options, frame: &SynthFrame, amplitude: &mut [f32; 65], band: &mut [f32; 65]) {
    if frame.active == 0 {
        *amplitude = [0.0; 65];
        *band = [0.0; 65];
        return;
    }
    let w0 = frame.fundamental;
    let period = 1.0 / w0;
    let mut gain = options.unvoiced_gain;
    gain = gain * fast_sqrt(32.0 / w0);
    for k in 0..65u32 {
        let mut x = period * (k as f32 * (1.0 / 128.0));
        x = x + 0.5;
        let mut l = x as i32;
        amplitude[k as usize] = 0.0;
        band[k as usize] = 0.0;
        if l <= 0 {
            if options.unvoiced_low_cut != 0 {
                continue;
            }
            l = 1;
        }
        if l > frame.harmonic_count {
            continue;
        }
        let bin_gain = if k == 1 {
            options.noise_gain_bin1
        } else if k <= 3 {
            options.noise_gain_bins23
        } else {
            1.0
        };
        let a = gain * frame.amplitude[l as usize];
        amplitude[k as usize] = a * bin_gain;
        band[k as usize] = frame.unvoiced[l as usize];
    }
}

fn fft128(re: &mut [f32; 128], im: &mut [f32; 128]) {
    for i in 0..128usize {
        let mut j = 0usize;
        for b in 0..7 {
            j |= ((i >> b) & 1) << (6 - b);
        }
        if i < j {
            re.swap(i, j);
            im.swap(i, j);
        }
    }
    let mut len = 2usize;
    while len <= 128 {
        let half = len >> 1;
        let step = 8192 / len;
        let mut base = 0usize;
        while base < 128 {
            for k in 0..half {
                let c = COS[k * step];
                let s = COS[(0x1800 + k * step) & 0x1fff];
                let p = base + half + k;
                let q = base + k;
                let xr = re[p];
                let xi = im[p];
                let tr = c * xr + s * xi;
                let ti = c * xi - s * xr;
                re[p] = re[q] - tr;
                im[p] = im[q] - ti;
                re[q] = tr + re[q];
                im[q] = ti + im[q];
            }
            base += len;
        }
        len *= 2;
    }
}

fn spectrum_bins(frame: &SynthFrame, weight: &[f32; HARMONIC_SLOTS], low_cut: i32, top: f32, out: &mut [f32; 257]) {
    let period = 1.0 / frame.fundamental;
    for k in 0..257u32 {
        let h = period * (k as f32 * (1.0 / 512.0));
        let l = (h + 0.5) as i32;
        let mut v = 0.0f32;
        if !(l <= 0 && low_cut != 0) {
            let mut m = if l > 0 { l } else { 1 };
            let count = frame.harmonic_count;
            let mut inside = true;
            if m > count {
                inside = false;
                if top > 0.0 {
                    let fl = count as f32;
                    let limit = (fl + 0.5) + top * fl;
                    if h < limit {
                        m = count;
                        inside = true;
                    }
                }
            }
            if inside {
                v = frame.amplitude[m as usize] * weight[m as usize];
            }
        }
        out[k as usize] = v;
    }
}

fn ifft512(re: &mut [f32; 512], im: &mut [f32; 512]) {
    for v in im.iter_mut() {
        *v = -*v;
    }
    fft512(re, im);
    for i in 0..512 {
        re[i] = re[i] * (1.0 / 512.0);
        im[i] = im[i] * (-1.0 / 512.0);
    }
}

fn glide_span(start: i32, end: i32) -> (i32, i32) {
    let start = if start < 0 { 0 } else { start };
    let end = if end >= FRAME_SAMPLES as i32 { FRAME_SAMPLES as i32 } else { end };
    if end > start {
        (start, end)
    } else {
        (0, FRAME_SAMPLES as i32)
    }
}

fn harmonics_tracked(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES], count: i32, previous_increment: u64) {
    let mut current_increment = previous_increment;
    if frame.active != 0 {
        current_increment = phase_increment(frame.fundamental);
    }
    let mut phase = [0u64; FRAME_SAMPLES];
    let (start, end) = glide_span(options.pitch_glide_start, options.pitch_glide_end);
    let slope = (current_increment.wrapping_sub(previous_increment) as i64) / ((end - start) as i64);
    let half_slope = ((slope as u64).wrapping_add((slope as u64) >> 63) as i64) >> 1;
    let mut acc = state.fundamental_phase;
    let mut freq = previous_increment;
    for n in 0..FRAME_SAMPLES as i64 {
        phase[n as usize] = acc;
        let mut step = freq.wrapping_add(half_slope as u64);
        let mut next = freq.wrapping_add(slope as u64);
        if n >= end as i64 {
            next = freq;
            step = current_increment;
        }
        if (n as u64) < (start as u32 as u64) {
            step = previous_increment;
        } else {
            freq = next;
        }
        acc = step.wrapping_add(acc);
    }
    state.fundamental_phase = acc;

    let prev = &state.previous;
    for l in 1..=count as i64 {
        let lu = l as usize;
        let in_prev = if prev.active != 0 { l <= prev.harmonic_count as i64 } else { false };
        let in_cur = if frame.active != 0 { l <= frame.harmonic_count as i64 } else { false };
        let mut amp_prev = if in_prev { prev.amplitude[lu] } else { 0.0 };
        let mut amp_cur = if in_cur { frame.amplitude[lu] } else { 0.0 };
        let voi_prev = if in_prev { prev.voiced[lu] } else { 0.0 };
        let voi_cur = if in_cur { frame.voiced[lu] } else { 0.0 };
        if voi_prev == 0.0 && voi_cur == 0.0 {
            continue;
        }
        let both = in_prev && in_cur;
        if both && options.amplitude_frequency_map != 0 && voi_prev > 0.0 && voi_cur > 0.0 {
            let mut x = (l as u32) as f32;
            x = frame.fundamental * x;
            x = x / prev.fundamental;
            let mut i = x as i32;
            let mut fraction = x - (x as i32) as f32;
            if i < 1 {
                fraction = 0.0;
            }
            i = if i > 1 { i } else { 1 };
            let prev_count = prev.harmonic_count;
            let frac = if i < prev_count { fraction } else { 0.0 };
            i = if i < prev_count { i } else { prev_count };
            amp_prev = prev.amplitude[i as usize];
            if frac > 0.0 && amp_prev > 0.0 && prev.amplitude[(i + 1) as usize] > 0.0 {
                let l0 = fast_log2(amp_prev);
                let l1 = fast_log2(prev.amplitude[(i + 1) as usize]);
                let l0b = fast_log2(prev.amplitude[i as usize]);
                let mut y = l1 - l0b;
                y = frac * y;
                y = l0 + y;
                amp_prev = fast_exp2(y);
            }
        }
        if !in_prev || (voi_prev == 0.0 && options.amplitude_hold != 0) {
            amp_prev = amp_cur;
        }
        if !in_cur || (options.amplitude_hold != 0 && voi_cur == 0.0) {
            amp_cur = amp_prev;
        }
        let (lo, hi) = if !both {
            (options.harmonic_fade_start, options.harmonic_fade_end)
        } else if voi_cur < voi_prev {
            (options.voicing_off_start, options.voicing_off_end)
        } else {
            (options.voicing_on_start, options.voicing_on_end)
        };
        let phase_cur = if in_cur { frame.phase[lu] } else { prev.phase[lu] };
        let mut phase_prev = phase_cur;
        if in_prev {
            phase_prev = prev.phase[lu];
        }
        let dphase = phase_cur - phase_prev;
        let round = if dphase >= 0.0 { 0.5 } else { -0.5 };
        let use_log = (amp_cur > 0.0 && amp_prev > 0.0) && options.amplitude_log_interp != 0;
        let (amp_start, amp_end) = glide_span(options.amplitude_glide_start, options.amplitude_glide_end);
        let (ratio, amp_slope);
        if use_log {
            let lc = fast_log2(amp_cur);
            let lp = fast_log2(amp_prev);
            let y = lc - lp;
            let r = 1.0 / (amp_end - amp_start) as f32;
            ratio = fast_exp2(r * y);
            amp_slope = 0.0f32;
        } else {
            let d = amp_cur - amp_prev;
            let r = 1.0 / (amp_end - amp_start) as f32;
            amp_slope = d * r;
            ratio = 1.0f32;
        }
        let phase_wrap = dphase - ((dphase + round) as i32) as f32;
        let voicing_span = hi - lo;
        let dvoicing = voi_cur - voi_prev;
        let mut amp = amp_prev;
        for n in 0..FRAME_SAMPLES as u64 {
            if n < (amp_start as u32 as u64) || (n as i64) >= amp_end as i64 {
                amp = if (n as i64) < amp_end as i64 { amp } else { amp_cur };
            } else if use_log {
                amp = ratio * amp;
            } else {
                amp = amp_prev + amp_slope * ((n as i32) - amp_start + 1) as f32;
            }
            let t = ((n + 1) as u32) as f32;
            let mut phi = t * ONE_OVER_160;
            phi = phase_wrap * phi;
            phi = phase_prev + phi;
            let mut v = t - lo;
            v = v / voicing_span;
            v = clamp01(v);
            v = dvoicing * v;
            v = voi_prev + v;
            let mut x = phase[n as usize].wrapping_mul(l as u64);
            let offset = to_fixed64(phi, 32);
            v = v * amp;
            x = x.wrapping_add((offset as u64) << 32);
            x = x.wrapping_add(1u64 << 50);
            x >>= 51;
            v = v * COS[x as usize];
            out[n as usize] = out[n as usize] + v;
        }
    }
}

fn harmonics_accumulated(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES], count: i32, previous_increment: u64) {
    let cur_active = frame.active;
    let mut current_increment = previous_increment;
    if cur_active != 0 {
        current_increment = phase_increment(frame.fundamental);
    }
    let cur_count = frame.harmonic_count as i64;
    let prev_count = state.previous.harmonic_count as i64;
    let prev_active = state.previous.active;
    for l in 1..=count as i64 {
        let lu = l as usize;
        let absent_prev = !(prev_active != 0 && l <= prev_count);
        let absent_cur = !(cur_active != 0 && l <= cur_count);
        let mut amp_prev = 0.0f32;
        let mut amp_cur = 0.0f32;
        if !absent_prev {
            amp_prev = state.previous.amplitude[lu] * state.previous.voiced[lu];
        }
        if !absent_cur {
            amp_cur = frame.amplitude[lu] * frame.voiced[lu];
        }
        let freq_cur = current_increment.wrapping_mul(l as u64);
        let mut acc = state.harmonic_phase[lu];
        let mut freq_prev = previous_increment.wrapping_mul(l as u64);
        if absent_prev {
            freq_prev = freq_cur;
        }
        let mut delta = freq_cur.wrapping_sub(freq_prev) as i64;
        if absent_cur {
            delta = 0;
        }
        let h = multiply_high(delta, 0x6666666666666667);
        let step = (h >> 6) + ((h as u64) >> 63) as i64;
        if amp_prev == 0.0 && amp_cur == 0.0 {
            acc = (step as u64).wrapping_mul(12800).wrapping_add(freq_prev.wrapping_mul(160)).wrapping_add(acc);
            state.harmonic_phase[lu] = acc;
            continue;
        }
        let mut fade = false;
        if amp_prev != 0.0 && amp_cur == 0.0 {
            fade = if l > cur_count { false } else { cur_active != 0 };
        }
        let mut freq = (((h >> 7) + ((h as u64) >> 63) as i64) as u64).wrapping_add(freq_prev);
        let mut damp = amp_cur - amp_prev;
        damp = damp * ONE_OVER_160;
        for n in 0..FRAME_SAMPLES as u64 {
            let mut a;
            let fade_end = options.voiced_fade_end;
            let fade_start = options.voiced_fade_start;
            if fade && fade_end > fade_start {
                let mut x = (n as u32) as f32 - fade_start;
                let y = fade_end - fade_start;
                x = x / y;
                x = clamp01(x);
                x = x * 0.5;
                x = cosine_interpolated(x);
                x = x * 0.5;
                x = x + 0.5;
                a = amp_prev * x;
            } else {
                a = damp * ((n + 1) as u32) as f32;
                a = amp_prev + a;
            }
            a = a * COS[(acc.wrapping_add(1u64 << 50) >> 51) as usize];
            out[n as usize] = out[n as usize] + a;
            acc = freq.wrapping_add(acc);
            freq = freq.wrapping_add(step as u64);
        }
        state.harmonic_phase[lu] = acc;
    }
}

fn noise_blocks(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES]) {
    let mut amp0 = [0.0f32; 65];
    let mut band0 = [0.0f32; 65];
    let mut amp1 = [0.0f32; 65];
    let mut band1 = [0.0f32; 65];
    let mut log0 = [0.0f32; 65];
    let mut log1 = [0.0f32; 65];
    noise_bins(options, &state.previous, &mut amp0, &mut band0);
    noise_bins(options, frame, &mut amp1, &mut band1);
    let mut none = true;
    for k in 0..65 {
        if band0[k] == 0.0 && band1[k] == 0.0 {
            continue;
        }
        let mut x = amp0[k];
        let mut y = amp1[k];
        if x == 0.0 {
            amp0[k] = y;
            x = y;
        }
        if y == 0.0 {
            amp1[k] = x;
            y = x;
        }
        log0[k] = if x > 0.0 { fast_log2(x) } else { 0.0 };
        log1[k] = if y > 0.0 { fast_log2(y) } else { 0.0 };
        none = false;
    }
    if none {
        return;
    }
    let mut white_re = [0.0f32; 128];
    let mut white_im = [0.0f32; 128];
    let mut re: [f32; 128];
    let mut im: [f32; 128];
    let window = state.window80;
    for block in 0..4usize {
        let pos = ((40 * block + 40) as u32) as f32;
        let x = (pos - options.voicing_off_start) / (options.voicing_off_end - options.voicing_off_start);
        let y = (pos - options.voicing_on_start) / (options.voicing_on_end - options.voicing_on_start);
        let fall = clamp01(x);
        let rise = clamp01(y);
        if options.noise_white != 0 {
            white_im = [0.0; 128];
            for n in 0..128 {
                let mut v = 0.0f32;
                if n < 80 {
                    state.random = next_random(state.random);
                    v = (state.random >> 8) as f32 * (1.0 / 8388608.0);
                    v = v + -1.0;
                    v = window[n] * v;
                }
                white_re[n] = v;
            }
            fft128(&mut white_re, &mut white_im);
        }
        let frame_pos = pos * ONE_OVER_160;
        re = [0.0; 128];
        im = [0.0; 128];
        for k in 0..63usize {
            state.random = next_random(state.random);
            let mut ph = state.random >> 19;
            if ((k + 1) as i64) < options.noise_coherent_bins as i64 {
                let mut jitter = (ph.wrapping_sub(4096) as i32) as f32;
                jitter = options.noise_phase_jitter * jitter;
                let ji = jitter as i32;
                let mut v = ((0xa00 * (k + 1)) as u32).wrapping_add(state.noise_phase[k]);
                v = v.wrapping_add(ji as u32);
                ph = v & 0x1fff;
                state.noise_phase[k] = ph;
            }
            let bp = band0[k + 1];
            if bp == 0.0 && band1[k + 1] == 0.0 {
                continue;
            }
            let x0 = amp0[k + 1];
            let x1 = amp1[k + 1];
            let m;
            if x0 > 0.0 && x1 > 0.0 && options.amplitude_log_interp != 0 {
                let mut d = log1[k + 1] - log0[k + 1];
                d = frame_pos * d;
                m = fast_exp2(log0[k + 1] + d);
            } else {
                let mut d = x1 - x0;
                d = frame_pos * d;
                m = x0 + d;
            }
            let bc = band1[k + 1];
            let d = bc - bp;
            let mut g = if bc > bp { fall } else { rise };
            g = d * g;
            g = bp + g;
            g = m * g;
            if g == 0.0 {
                continue;
            }
            let (vr, vi);
            if options.noise_white != 0 {
                let mut a = g * white_re[k + 1];
                a = a * WHITE_NOISE_SCALE;
                let mut b = g * white_im[k + 1];
                b = b * WHITE_NOISE_SCALE;
                vr = a;
                vi = b;
            } else {
                vr = g * COS[ph as usize];
                vi = g * COS[((ph + 0x1800) & 0x1fff) as usize];
            }
            re[k + 1] = vr;
            im[k + 1] = vi;
            re[127 - k] = vr;
            im[127 - k] = -vi;
        }
        for v in im.iter_mut() {
            *v = -*v;
        }
        fft128(&mut re, &mut im);
        for n in 0..80usize {
            let mut w = 1.0f32;
            if options.noise_white == 0 {
                w = window[n];
            }
            let mut v = re[n] * (1.0 / 128.0);
            v = v * w;
            let idx = 40 * block + n;
            if idx <= 159 {
                out[idx] = v + out[idx];
            } else {
                state.overlap[idx - 160] = v + state.overlap[idx - 160];
            }
        }
    }
}

fn noise_single(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES]) {
    let mut bins = [0.0f32; 257];
    let mut noise = [0.0f32; 320];
    let mut re = [0.0f32; 512];
    let mut im = [0.0f32; 512];
    let mut gain = options.unvoiced_gain;
    gain = gain * fast_sqrt(128.0 / frame.fundamental);
    let offset = options.noise_offset as i64;
    spectrum_bins(frame, &frame.unvoiced, options.unvoiced_low_cut, options.unvoiced_top_extend, &mut bins);
    let any = bins.iter().any(|&b| b != 0.0);
    if any {
        let mut r = state.random;
        for k in 0..257usize {
            r = next_random(r);
            if (k & 0xff) == 0 {
                re[k] = 0.0;
                im[k] = 0.0;
                continue;
            }
            let a = gain * bins[k];
            let c = a * COS[(r >> 19) as usize];
            re[k] = c;
            let s = COS[(((r >> 19) + 0x1800) & 0x1fff) as usize];
            im[k] = a * s;
            re[512 - k] = c;
            im[512 - k] = -(a * s);
        }
        state.random = r;
        ifft512(&mut re, &mut im);
        for n in 0..320 {
            noise[n] = re[n] * state.window320[n];
        }
    }
    for j in 0..320i64 {
        let idx = offset + j;
        if idx <= 159 {
            out[idx as usize] = out[idx as usize] + noise[j as usize];
        } else {
            let i = (idx - 160) as usize;
            state.overlap[i] = state.overlap[i] + noise[j as usize];
        }
    }
}

fn add_pulses(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES]) {
    let mut weights = [0.0f32; 257];
    let mut re = [0.0f32; 512];
    let mut im = [0.0f32; 512];
    let mut pulse = [0.0f32; 512];
    let mut gain = options.pulse_gain;
    gain = gain * fast_sqrt(40.0 / frame.fundamental);
    spectrum_bins(frame, &frame.pulse, 0, options.unvoiced_top_extend, &mut weights);
    for k in 0..257u32 {
        let f = k as f32 * 15.625;
        if !(f < options.pulse_highpass_hz) {
            break;
        }
        weights[k as usize] = 0.0;
    }
    if options.pulse_minimum_phase != 0 {
        for k in 0..257usize {
            let mut x = (gain * weights[k]).max(LOG_FLOOR);
            x = fast_log2(x) * LN2;
            re[k] = x;
            im[k] = 0.0;
            if k & 0xff != 0 {
                re[512 - k] = x;
                im[512 - k] = 0.0;
            }
        }
        ifft512(&mut re, &mut im);
        for k in 1..256usize {
            re[k] = re[k] + re[k];
            re[512 - k] = 0.0;
        }
        im = [0.0; 512];
        fft512(&mut re, &mut im);
        for k in 0..512usize {
            let m = fast_exp2(re[k] * LOG2_E);
            let mut p = im[k] * ONE_OVER_TWO_PI;
            re[k] = m * cosine_interpolated(p);
            p = p + -0.25;
            im[k] = m * cosine_interpolated(p);
        }
        ifft512(&mut re, &mut im);
        for n in 0..256 {
            pulse[n] = 0.0;
            pulse[256 + n] = re[n];
        }
    } else {
        for k in 0..257usize {
            let mut x = gain * weights[k];
            if k == 256 {
                x = 0.0;
            }
            re[k] = x;
            im[k] = 0.0;
            if k & 0xff != 0 {
                re[512 - k] = x;
                im[512 - k] = 0.0;
            }
        }
        ifft512(&mut re, &mut im);
        for n in 0..512usize {
            pulse[n] = re[n ^ 0x100];
        }
    }
    let length = options.pulse_length;
    for n in 0..512usize {
        let mut d = n as f32 - 256.0;
        if n < 256 {
            d = -d;
        }
        let mut v = 0.0f32;
        if !(d > length) {
            v = pulse[n];
            let mut x = d * 0.5;
            if d != 0.0 {
                x = x / length;
            }
            x = cosine_interpolated(x);
            x = x * 0.5;
            x = x + 0.5;
            v = v * x;
        }
        pulse[n] = v;
    }
    for i in 0..frame.pulse_count.max(0) as usize {
        let mut pos = ((options.pulse_shift as u32).wrapping_add(frame.pulse_position[i] as u32) as i32) as i64;
        let pulse_gain = frame.pulse_gain[i];
        for j in 0..512usize {
            let v = pulse[j];
            if !(v == 0.0 || pos < 256) {
                if pos < 256 + FRAME_SAMPLES as i64 {
                    let k = (pos - 256) as usize;
                    out[k] = pulse_gain * v + out[k];
                } else if pos < 256 + 3 * FRAME_SAMPLES as i64 {
                    let k = (pos - 416) as usize;
                    state.overlap[k] = pulse_gain * v + state.overlap[k];
                }
            }
            pos += 1;
        }
    }
}

pub fn synth_reset(state: &mut SynthState, options: &Options) {
    *state = SynthState::default();
    let mut r = (options.noise_seed as u32).wrapping_add(SEED_OFFSET);
    state.random = r;
    for i in 0..320u32 {
        let mut x = i as f32 + 0.5;
        x = x / 640.0;
        x = x + -0.25;
        state.window320[i as usize] = cosine_interpolated(x);
    }
    for i in 0..80u32 {
        let mut x = i as f32 + 0.5;
        x = x / 160.0;
        x = x + -0.25;
        state.window80[i as usize] = cosine_interpolated(x);
    }
    let mut q = 0u32;
    for j in 0..HARMONIC_SLOTS as u64 {
        let v = if options.initial_phase == 2 {
            (q.wrapping_mul(j as u32) as u64) << 32
        } else if options.initial_phase == 1 {
            r = next_random(r);
            state.random = r;
            (r as u64) << 32
        } else {
            0
        };
        state.harmonic_phase[j as usize] = v;
        q = q.wrapping_add(0x9000000);
    }
}

pub fn synth_comfort_noise(state: &mut SynthState, level: f32, out: &mut [f32; FRAME_SAMPLES]) {
    let mut r = state.random;
    for o in out.iter_mut() {
        r = next_random(r);
        let mut u = (r >> 8) as f32 * (1.0 / 8388608.0);
        u = u + -1.0;
        *o = level * u * SQRT3;
    }
    state.random = r;
}

pub fn synth_frame(state: &mut SynthState, options: &Options, frame: &SynthFrame, out: &mut [f32; FRAME_SAMPLES]) {
    out.copy_from_slice(&state.overlap[..FRAME_SAMPLES]);
    for n in 0..FRAME_SAMPLES {
        state.overlap[n] = state.overlap[FRAME_SAMPLES + n];
        state.overlap[FRAME_SAMPLES + n] = 0.0;
    }
    if frame.active == 0 && state.previous.active == 0 {
        state.previous = *frame;
        return;
    }
    let lc = frame.harmonic_count;
    let lp = state.previous.harmonic_count;
    let count = if lc > lp { lc } else { lp };
    let pitch_from = if state.previous.active == 0 { frame.fundamental } else { state.previous.fundamental };
    let previous_increment = phase_increment(pitch_from);
    if options.phase_tracking == 1 {
        harmonics_tracked(state, options, frame, out, count, previous_increment);
    } else if count >= 1 {
        harmonics_accumulated(state, options, frame, out, count, previous_increment);
    }
    if options.noise_method == 1 {
        noise_blocks(state, options, frame, out);
    }
    if frame.active != 0 {
        if options.noise_method == 0 {
            noise_single(state, options, frame, out);
        }
        if frame.pulse_count >= 1 {
            add_pulses(state, options, frame, out);
        }
    }
    for o in out.iter_mut() {
        if FLUSH_BELOW > o.abs() {
            *o = 0.0;
        }
    }
    state.previous = *frame;
}
