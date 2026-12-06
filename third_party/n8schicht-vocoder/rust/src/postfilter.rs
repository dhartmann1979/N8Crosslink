//! N8 (Rust): optional post filter after synthesis. Off by default (option `postfilter` = 0).
use crate::synth::FRAME_SAMPLES;

#[derive(Clone, Copy, Default)]
pub struct PostFilter {
    state: [f32; 4],
}

impl PostFilter {
    pub fn process(&mut self, _buf: &mut [f32; FRAME_SAMPLES], _strength: f32) {
        let _ = &mut self.state;
    }
}
