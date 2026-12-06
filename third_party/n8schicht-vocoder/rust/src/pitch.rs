//! Pitch tracking (Viterbi over the pitch grid, decided a fixed number of frames late) and the pitch network.
use crate::consts::*;
use crate::enc_tables::*;
use crate::fastmath::*;

pub const TRACKER_STATES: usize = 120;
pub const TRACKER_MAX_DEPTH: usize = 4;
pub const NET_FRAMES: usize = 6;
pub const NET_OUTPUTS: usize = 121;
pub const NET_USED_FEATURES: usize = 76;
const NET_SPARSE_INPUTS: usize = 92;

#[derive(Clone)]
pub struct PitchTracker {
    pub state_count: i32,
    pub depth: i32,
    pub frames: i32,
    pub score: [f32; TRACKER_STATES],
    pub predecessor: [[u8; TRACKER_STATES]; TRACKER_MAX_DEPTH + 1],
}

impl Default for PitchTracker {
    fn default() -> Self {
        PitchTracker { state_count: 0, depth: 0, frames: 0, score: [0.0; TRACKER_STATES], predecessor: [[0; TRACKER_STATES]; TRACKER_MAX_DEPTH + 1] }
    }
}

impl PitchTracker {
    pub fn reset(&mut self, states: i32, depth: i32) {
        *self = PitchTracker::default();
        self.state_count = states;
        self.depth = if depth < TRACKER_MAX_DEPTH as i32 { depth } else { TRACKER_MAX_DEPTH as i32 };
    }

    /// Adds a frame: cost[state], transition[|from - to|]. Scores stay relative to the best one.
    pub fn push(&mut self, cost: &[f32; TRACKER_STATES], transition: &[f32; TRACKER_STATES]) {
        let n = self.state_count as usize;
        if self.frames == 0 {
            self.score[..n].copy_from_slice(&cost[..n]);
            self.frames = 1;
            return;
        }
        if n >= 1 {
            let slot = (self.frames % (self.depth + 1)) as usize;
            let mut next = [0.0f32; TRACKER_STATES];
            let mut back = [0u8; TRACKER_STATES];
            let mut lowest = HUGE;
            let mut floor_cost = [0.0f32; TRACKER_STATES];
            let mut m = HUGE;
            for d in (0..n).rev() {
                m = if transition[d] < m { transition[d] } else { m };
                floor_cost[d] = m;
            }
            let sc = &self.score;
            let mut smin = HUGE;
            for i in 0..n {
                smin = if sc[i] < smin { sc[i] } else { smin };
            }
            for j in 0..n {
                let mut best = sc[j] + transition[0];
                let mut from = j;
                for d in 1..n {
                    if floor_cost[d] + smin >= best {
                        break;
                    }
                    let td = transition[d];
                    if j >= d {
                        let i = j - d;
                        let c = sc[i] + td;
                        if c < best || (c == best && i < from) {
                            best = c;
                            from = i;
                        }
                    }
                    let i = j + d;
                    if i < n {
                        let c = sc[i] + td;
                        if c < best {
                            best = c;
                            from = i;
                        }
                    }
                }
                back[j] = from as u8;
                best = best + cost[j];
                next[j] = best;
                if best < lowest {
                    lowest = best;
                }
            }
            self.predecessor[slot] = back;
            for i in 0..n {
                self.score[i] = next[i] - lowest;
            }
        }
        self.frames += 1;
    }

    /// The state on the best path, `lag` frames before the newest.
    pub fn decide(&self, lag: i32) -> usize {
        let mut state = 0usize;
        let mut best = HUGE;
        for i in 0..self.state_count as usize {
            if self.score[i] < best {
                best = self.score[i];
                state = i;
            }
        }
        let stop = self.frames - lag - 1;
        let mut f = self.frames - 1;
        while f > stop && f >= 0 {
            state = self.predecessor[(f % (self.depth + 1)) as usize][state] as usize;
            f -= 1;
        }
        state
    }
}

#[inline]
fn to_int8(x: f32) -> i8 {
    let x = x + if x >= 0.0 { 0.5 } else { -0.5 };
    let mut q = x as i32;
    q = if q > -127 { q } else { -127 };
    q = if q < 127 { q } else { 127 };
    q as i8
}

#[inline]
fn dot_s8(a: &[i8], b: &[i8]) -> i32 {
    let mut acc = 0i32;
    for (x, y) in a.iter().zip(b.iter()) {
        acc += *x as i32 * *y as i32;
    }
    acc
}

/// The pitch network over six frames of used features (oldest first, None before the start): log2 posteriors.
pub fn pitch_net_forward(frames: &[Option<&[f32; NET_USED_FEATURES]>; NET_FRAMES], out: &mut [f32; NET_OUTPUTS]) {
    let mut used = [[0i8; NET_USED_FEATURES]; NET_FRAMES];
    for f in 0..NET_FRAMES {
        for u in 0..NET_USED_FEATURES {
            let v = match frames[f] {
                Some(fr) => fr[u],
                None => 0.0,
            };
            used[f][u] = to_int8((v - NET_USED_MEAN[u]) * NET_USED_INV_STD[u] * NET_INPUT_SCALE);
        }
    }
    let mut input = [0i8; NET_SPARSE_INPUTS];
    let mut hidden1_q = [0i8; 160];
    let mut hidden2_q = [0i8; 96];
    let mut hidden1 = [0.0f32; 160];
    let mut hidden2 = [0.0f32; 96];
    for k in 0..NET_SPARSE_INPUTS {
        input[k] = used[NET_INPUT_FRAME[k] as usize][NET_INPUT_SLOT[k] as usize];
    }
    for o in 0..160 {
        let acc = dot_s8(&input, &NET_W1[o * NET_SPARSE_INPUTS..(o + 1) * NET_SPARSE_INPUTS]);
        let y = NET_BIAS1[o] + (NET_SCALE1[o] * NET_LAYER1_SCALE) * acc as f32;
        hidden1[o] = if y < 0.0 { 0.0 } else { y };
    }
    for o in 0..160 {
        hidden1_q[o] = to_int8(hidden1[o] * NET_HIDDEN1_SCALE);
    }
    for o in 0..96 {
        let acc = dot_s8(&hidden1_q, &NET_W2[o * 160..(o + 1) * 160]);
        let y = NET_BIAS2[o] + (NET_SCALE2[o] * NET_LAYER2_SCALE) * acc as f32;
        hidden2[o] = if y < 0.0 { 0.0 } else { y };
    }
    for o in 0..96 {
        hidden2_q[o] = to_int8(hidden2[o] * NET_HIDDEN2_SCALE);
    }
    for o in 0..NET_OUTPUTS {
        let acc = dot_s8(&hidden2_q, &NET_W3[o * 96..(o + 1) * 96]);
        out[o] = NET_BIAS3[o] + (NET_SCALE3[o] * NET_LAYER3_SCALE) * acc as f32;
    }
    let mut top = MINUS_HUGE;
    for o in 0..NET_OUTPUTS {
        top = if out[o] > top { out[o] } else { top };
    }
    let mut sum = 0.0f32;
    for o in 0..NET_OUTPUTS {
        sum = sum + fast_exp2((out[o] - top) * LOG2_E);
    }
    let offset = top + fast_log2(sum) * LN2;
    for o in 0..NET_OUTPUTS {
        out[o] = out[o] - offset;
    }
}
