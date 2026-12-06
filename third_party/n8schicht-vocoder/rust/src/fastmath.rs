//! The codec's own log2, exp2 and square root (series on the mantissa). The codec's output depends on their exact
//! results, so it uses these and never the C library's.

const SMALLEST_NORMAL: f32 = f32::from_bits(0x0080_0000); // 0x1p-126
const SQRT2: f32 = f32::from_bits(0x3fb5_04f3); // 0x1.6a09e6p+0
const TWO_OVER_LN2: f32 = f32::from_bits(0x4038_aa3b); // 0x1.715476p+1
const LN2: f32 = f32::from_bits(0x3f31_7218); // 0x1.62e43p-1

/// log2(x): atanh series on the mantissa folded into [sqrt(1/2), sqrt(2)). Below the smallest normal float
/// (0, negatives, subnormals, NaN) it returns -126.
#[inline]
pub fn fast_log2(x: f32) -> f32 {
    if !(x >= SMALLEST_NORMAL) {
        return -126.0;
    }
    let bits = x.to_bits();
    let mut m = f32::from_bits(0x3f80_0000 | (bits & 0x7f_ffff));
    let half = m * 0.5;
    let fold = m > SQRT2;
    if fold {
        m = half;
    }
    let exponent = (if fold { -126 } else { -127 }) + (bits >> 23) as i32;
    let t = (m + -1.0) / (m + 1.0);
    let t2 = t * t;
    let mut p = t2 * (1.0f32 / 9.0);
    p = p + 1.0f32 / 7.0;
    p = t2 * p;
    p = p + 1.0f32 / 5.0;
    p = t2 * p;
    p = p + 1.0f32 / 3.0;
    p = t2 * p;
    p = p + 1.0;
    let mut r = t * p;
    r = r * TWO_OVER_LN2;
    r + exponent as f32
}

/// 2^x: x clamped to [-126, 127], integer part (rounded half up) into the exponent, degree-7 Taylor series for the
/// rest. NaN gives 0.
#[inline]
pub fn fast_exp2(x: f32) -> f32 {
    if x.is_nan() {
        return 0.0;
    }
    let mut x = x;
    if x < -126.0 {
        x = -126.0;
    }
    if x > 127.0 {
        x = 127.0;
    }
    let mut whole = ((x + 0.5) + 200.0) as i32 - 200;
    let mut f = x - whole as f32;
    f = f * LN2;
    let mut p = f * (1.0f32 / 5040.0);
    p = p + 1.0f32 / 720.0;
    p = f * p;
    p = p + 1.0f32 / 120.0;
    p = f * p;
    p = p + 1.0f32 / 24.0;
    p = f * p;
    p = p + 1.0f32 / 6.0;
    p = f * p;
    p = p + 0.5;
    p = f * p;
    p = p + 1.0;
    let mut r = f * p;
    r = r + 1.0;
    if whole <= -126 {
        whole = -126;
    }
    if whole >= 127 {
        whole = 127;
    }
    r * f32::from_bits(0x3f80_0000u32.wrapping_add((whole as u32) << 23))
}

/// sqrt(x) = fast_exp2(fast_log2(x) / 2) above the smallest normal float, else 0.
#[inline]
pub fn fast_sqrt(x: f32) -> f32 {
    if !(x > SMALLEST_NORMAL) {
        return 0.0;
    }
    fast_exp2(fast_log2(x) * 0.5)
}
