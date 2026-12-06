//! The spectral shape quantiser: the 23 basis vectors per harmonic count L and the weighted three-stage tree search
//! over the shape codebooks.
use crate::consts::*;
use crate::dequant::{detail_row, DETAIL_COUNT};
use crate::tables::*;

pub const BASIS_ROWS: usize = 23;
pub const MIN_BASIS_HARMONICS: i32 = 9;
pub const MAX_BASIS_HARMONICS: i32 = 56;
pub const MAX_SHAPE_RESULTS: usize = 16;

#[inline]
fn inverse_dct(n: usize, element: usize, order: usize) -> f32 {
    INVERSE_DCT[n - 1][element][order]
}

#[derive(Clone)]
pub struct ShapeBasis {
    built: i32,
    values: [f32; BASIS_ROWS * MAX_BASIS_HARMONICS as usize],
}

impl Default for ShapeBasis {
    fn default() -> Self {
        ShapeBasis { built: -1, values: [0.0; BASIS_ROWS * MAX_BASIS_HARMONICS as usize] }
    }
}

#[derive(Clone, Copy, Default)]
pub struct ShapeCandidate {
    pub low: i32,
    pub high: i32,
    pub detail: [i32; 4],
    pub distortion: f32,
}

fn insert_best(values: &mut [f32; 16], ids: &mut [i32; 16], count: &mut usize, capacity: usize, value: f32, id: i32) {
    let n = *count;
    if n == capacity && value >= values[capacity - 1] {
        return;
    }
    let mut pos;
    if n < capacity {
        *count = n + 1;
        pos = n;
    } else {
        pos = capacity - 1;
    }
    while pos >= 1 && values[pos - 1] > value {
        values[pos] = values[pos - 1];
        ids[pos] = ids[pos - 1];
        pos -= 1;
    }
    values[pos] = value;
    ids[pos] = id;
}

#[inline]
fn dot4_from_zero(a: &[f32], b: &[f32]) -> f32 {
    let p = [a[0] * b[0], a[1] * b[1], a[2] * b[2], a[3] * b[3]];
    let mut s = p[0] + 0.0;
    s = s + p[1];
    s = s + p[2];
    s = s + p[3];
    s
}

#[inline]
fn dot4(a: &[f32], b: &[f32]) -> f32 {
    let p0 = a[0] * b[0];
    let p1 = a[1] * b[1];
    let p2 = a[2] * b[2];
    let p3 = a[3] * b[3];
    let mut s = p0 + p1;
    s = s + p2;
    s = s + p3;
    s
}

fn build_rows(l: usize, rows: &mut [f32]) {
    for v in rows[..BASIS_ROWS * l].iter_mut() {
        *v = 0.0;
    }
    let blocks = &BAND_SIZES[l];
    for row in 0..7 {
        let mut pair = [[0.0f32; 2]; 4];
        for i in 0..4 {
            pair[i][0] = inverse_dct(8, 2 * i, 1 + row);
            pair[i][1] = inverse_dct(8, 2 * i + 1, 1 + row);
        }
        let mut pos = 0usize;
        for b in 0..4 {
            let n = blocks[b];
            if n < 1 {
                continue;
            }
            let n = n as usize;
            let sum = (pair[b][0] + pair[b][1]) * 0.5;
            let difference = (pair[b][0] - pair[b][1]) * HALF_INV_SQRT2;
            let base = row * l + pos;
            pos += n;
            for e in 0..n {
                let mut v = sum * inverse_dct(n, e, 0);
                if n != 1 {
                    v = v + difference * inverse_dct(n, e, 1);
                }
                rows[base + e] = v;
            }
        }
    }
    let mut pos = 0usize;
    for b in 0..4 {
        let n = blocks[b] as usize;
        for r in 0..4 {
            if r + 2 >= n {
                continue;
            }
            let base = (7 + 4 * b + r) * l + pos;
            for e in 0..n {
                rows[base + e] = inverse_dct(n, e, 2 + r);
            }
        }
        pos = n + pos;
    }
    let reciprocal = RECIPROCAL_COUNT[l];
    for row in 0..BASIS_ROWS {
        let out = &mut rows[row * l..(row + 1) * l];
        let mut s = 0.0f32;
        for v in out.iter() {
            s = s + *v;
        }
        s = s * reciprocal;
        for v in out.iter_mut() {
            *v = *v - s;
        }
    }
}

impl ShapeBasis {
    /// The rows for harmonic count L (counts below 9 read the rows of 9, as the full table did).
    pub fn rows(&mut self, harmonic_count: i32) -> &[f32] {
        let l = harmonic_count;
        let key = if (MIN_BASIS_HARMONICS..=MAX_BASIS_HARMONICS).contains(&l) { l } else { MIN_BASIS_HARMONICS };
        if self.built != key {
            build_rows(key as usize, &mut self.values);
            self.built = key;
        }
        &self.values
    }
}

#[inline]
fn detail_flat(b: usize, e: usize) -> &'static [f32; 4] {
    detail_row(b, e)
}

/// Searches the shape fields for target x[L] under weights w[L]; returns the number of results written to out.
pub fn search_shape(basis: &mut ShapeBasis, l: i32, x: &[f32], w: &[f32], best_low: i32, best_high: i32, out: &mut [ShapeCandidate; MAX_SHAPE_RESULTS], result_count: usize) -> usize {
    let best_low = best_low.clamp(1, 16) as usize;
    let best_high = best_high.clamp(1, 16) as usize;
    let lu = l.max(0) as usize;
    let rows = basis.rows(l);
    // N8 (Rust): rows of counts below 9 are laid out with stride 9 (as in C++ they are read with stride L)
    let mut wx = [0.0f32; MAX_BASIS_HARMONICS as usize];
    let mut gram = [[0.0f32; BASIS_ROWS]; BASIS_ROWS];
    let mut correlation = [0.0f32; BASIS_ROWS];
    let mut high_energy = [0.0f32; 128];
    let mut detail_energy = [[0.0f32; 32]; 4];
    let mut low_values = [0.0f32; 16];
    let mut high_values = [0.0f32; 16];
    let mut residual1 = [0.0f32; BASIS_ROWS];
    let mut residual3 = [0.0f32; 16];
    let mut low_ids = [0i32; 16];
    let mut high_ids = [0i32; 16];
    let mut low_count = 0usize;
    let mut detail = [0i32; 4];
    let mut chosen: [&[f32; 4]; 4] = [&SHAPE_DETAIL1[0]; 4];

    let mut energy = 0.0f32;
    for i in 0..lu {
        wx[i] = w[i] * x[i];
        energy = energy + x[i] * wx[i];
    }
    for r in 0..BASIS_ROWS {
        let row = &rows[r * lu..r * lu + lu];
        let mut s = 0.0f32;
        for i in 0..lu {
            s = s + row[i] * wx[i];
        }
        correlation[r] = s;
        for t in 0..=r {
            let other = &rows[t * lu..t * lu + lu];
            let mut g = 0.0f32;
            for i in 0..lu {
                g = g + w[i] * row[i] * other[i];
            }
            gram[r][t] = g;
            gram[t][r] = g;
        }
    }
    for j in 0..128 {
        let p = &SHAPE_HIGH[j];
        let mut acc = 0.0f32;
        for a in 0..4 {
            acc = acc + dot4_from_zero(&gram[3 + a][3..7], p) * p[a];
        }
        high_energy[j] = acc;
    }
    for b in 0..4 {
        let n = DETAIL_COUNT[b];
        for e in 0..n {
            let p = detail_flat(b, e);
            let mut acc = 0.0f32;
            for a in 0..4 {
                acc = acc + dot4_from_zero(&gram[7 + 4 * b + a][7 + 4 * b..7 + 4 * b + 4], p) * p[a];
            }
            detail_energy[b][e] = acc;
        }
    }
    for j in 0..512 {
        let p = &SHAPE_LOW[j];
        let mut low_energy_j = 0.0f32;
        for a in 0..3 {
            let mut q = 0.0f32;
            for b in 0..3 {
                q = q + gram[a][b] * p[b];
            }
            low_energy_j = low_energy_j + q * p[a];
        }
        let mut t = p[0] * correlation[0];
        let u1 = p[1] * correlation[1];
        let u2 = p[2] * correlation[2];
        t = t + u1;
        t = t + u2;
        t = t + t;
        insert_best(&mut low_values, &mut low_ids, &mut low_count, best_low, (energy + low_energy_j) - t, j as i32);
    }
    let mut results = 0usize;
    for i1 in 0..low_count {
        let j1 = low_ids[i1] as usize;
        let p1 = &SHAPE_LOW[j1];
        let mut high_count = 0usize;
        for r in 3..BASIS_ROWS {
            let mut s = correlation[r];
            for a in 0..3 {
                s = s - gram[r][a] * p1[a];
            }
            residual1[r] = s;
        }
        let v1 = low_values[i1];
        for j in 0..128 {
            let mut t = dot4(&SHAPE_HIGH[j], &residual1[3..7]);
            t = t + t;
            insert_best(&mut high_values, &mut high_ids, &mut high_count, best_high, (v1 + high_energy[j]) - t, j as i32);
        }
        for i2 in 0..high_count {
            let j2 = high_ids[i2] as usize;
            let p2 = &SHAPE_HIGH[j2];
            for r in 0..16 {
                let mut s = residual1[7 + r];
                for a in 0..4 {
                    s = s - gram[7 + r][3 + a] * p2[a];
                }
                residual3[r] = s;
            }
            for b in 0..4 {
                let n = DETAIL_COUNT[b];
                let mut arg = 0usize;
                let mut best = HUGE;
                for e in 0..n {
                    let mut t = dot4(detail_flat(b, e), &residual3[4 * b..4 * b + 4]);
                    t = t + t;
                    let s = detail_energy[b][e] - t;
                    if s < best {
                        best = s;
                        arg = e;
                    }
                }
                detail[b] = arg as i32;
                chosen[b] = detail_flat(b, arg);
            }
            let mut distortion = high_values[i2];
            for r in 0..16 {
                let mut s = residual3[r] * -2.0;
                for t in 0..16 {
                    s = s + gram[7 + r][7 + t] * chosen[t >> 2][t & 3];
                }
                s = s * chosen[r >> 2][r & 3];
                distortion = distortion + s;
            }
            let (mut pos, count);
            if results < result_count {
                count = results + 1;
                pos = results;
            } else {
                count = results;
                if !(distortion < out[results - 1].distortion) {
                    continue;
                }
                pos = result_count - 1;
            }
            while pos >= 1 && out[pos - 1].distortion > distortion {
                out[pos] = out[pos - 1];
                pos -= 1;
            }
            out[pos] = ShapeCandidate { low: j1 as i32, high: j2 as i32, detail, distortion };
            results = count;
        }
    }
    results
}
