// Decoder tables: harmonic classes, phase taps, tones.
// Generated from the C++ sources (third_party/n8schicht-vocoder/src) by tools/gen_rust_tables.cc. Do not edit.
// GPL-3.0-or-later.
#![allow(clippy::all)]
#![allow(clippy::excessive_precision)]

pub static HARMONIC_CLASS: [[u8; 16]; 32] = [
    *b"VVVVVVVVVVVVVVVV",
    *b"VVVVVVVVVVVVVVMM",
    *b"VVVVVVVVVVVVVVUU",
    *b"VVVVVVVVVVMVVVVV",
    *b"VVVVVVVVVVVVUUUU",
    *b"VVVVUVVVVVVVVVVV",
    *b"VVVVVVUVVVVVVVVV",
    *b"VVVVVVVVVVUVVVVV",
    *b"VVVVVVVVUUUUUUUU",
    *b"VVVVVVVVVVUUUUUU",
    *b"VVVVVVUUUUUUUUUU",
    *b"VVVVVVUUUUUUUMMM",
    *b"VVVVUUUUUUUUUUUU",
    *b"VVVVMMUUUUUUUUUU",
    *b"VVUUUUUUUUUUUUUU",
    *b"MMMMMMUUUUUUUUUU",
    *b"UUUUUUUUUUUUUUUU",
    *b"MMUUUUUUUUUUUUUU",
    *b"QQUUUUUUUUUUUUUU",
    *b"QQQQUUUUUUUUUUUU",
    *b"QQQQQQQQQQQQQQQQ",
    *b"UUUQQQUUUUUUUUUU",
    *b"UUUUUUUUUUUUUQQQ",
    *b"UUUUUUUUUQQQQQQQ",
    *b"PPPPPPPPPPPPPPPP",
    *b"UUUPPPPPPPPPPPPP",
    *b"QQUUUUUUUUUUUUUU",
    *b"UUUQQQUUUUUUUUUU",
    *b"QQQQQQQQQQQQQQQQ",
    *b"QQQQUUUUUUUUUUUU",
    *b"UUUUUUUUUUUUUQQQ",
    *b"UUUUUUUUUUUQQQQQ",
];

pub static PHASE_TAP_WEIGHT: [f32; 33] = [
    0.0, 1.0, 0.5, 0.333333343, 0.25, 0.200000003, 0.166666672, 0.142857149, 
    0.125, 0.111111112, 0.100000001, 0.0909090936, 0.0833333358, 0.0769230798, 0.0714285746, 0.0666666701, 
    0.0625, 0.0588235296, 0.055555556, 0.0526315793, 0.0500000007, 0.0476190485, 0.0454545468, 0.0434782617, 
    0.0416666679, 0.0399999991, 0.0384615399, 0.0370370373, 0.0357142873, 0.0344827585, 0.0333333351, 0.0322580636, 
    0.03125, 
];

pub static KEYPAD_LOW: [f32; 4] = [
    697.0, 770.0, 852.0, 941.0, 
];

pub static KEYPAD_HIGH: [f32; 4] = [
    1209.0, 1336.0, 1477.0, 1633.0, 
];

pub static KEYPAD_LOW_INDEX: [usize; 16] = [
    3,0,0,0,1,1,1,2,2,2,0,1,2,3,3,3,
];

pub static KEYPAD_HIGH_INDEX: [usize; 16] = [
    1,0,1,2,0,1,2,0,1,2,3,3,3,3,0,2,
];

pub static TONE_SET_LOW: [f32; 4] = [
    606.0, 672.0, 743.0, 820.0, 
];

pub static TONE_SET_HIGH: [f32; 4] = [
    1052.0, 1162.0, 1297.0, 1430.0, 
];

pub static TONE_SET_INDEX: [[usize; 2]; 16] = [[3, 1], [0, 0], [0, 1], [0, 2], [1, 0], [1, 1], [1, 2], [2, 0], [2, 1], [2, 2], [0, 3], [1, 3], [2, 3], [3, 3], [3, 0], [3, 2], ];
