//! 512-point complex FFT (radix 2, decimation in time, twiddles from the cosine table).
use crate::tables::COSINE;

/// In-place forward transform (kernel e^-j), unscaled.
pub fn fft512(re: &mut [f32; 512], im: &mut [f32; 512]) {
    let mut j: usize = 0;
    for i in 0..512usize {
        if i < j {
            re.swap(i, j);
            im.swap(i, j);
        }
        let mut bit = 0x100usize;
        while bit != 0 && (j & bit) != 0 {
            j ^= bit;
            bit >>= 1;
        }
        j |= bit;
    }
    let mut size = 2usize;
    let mut shift = 1u32;
    while size <= 512 {
        let half = size >> 1;
        let step = 8192usize >> shift;
        let mut start = 0usize;
        while start < 512 {
            for k in 0..half {
                let c = COSINE[k * step];
                let s = COSINE[(6144 + k * step) & 8191];
                let top = start + k;
                let bottom = start + half + k;
                let xr = re[bottom];
                let xi = im[bottom];
                let mut tr = c * xr;
                tr = tr + s * xi;
                let mut ti = c * xi;
                ti = ti - s * xr;
                re[bottom] = re[top] - tr;
                im[bottom] = im[top] - ti;
                re[top] = tr + re[top];
                im[top] = ti + im[top];
            }
            start += size;
        }
        size <<= 1;
        shift += 1;
    }
}
