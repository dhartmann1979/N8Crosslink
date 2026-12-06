//! n8vocoder-tool: encode / decode / round trip of WAV files (8 kHz, 16-bit, mono) and a speed test.
//!
//!   n8vocoder-tool roundtrip in.wav out.wav [enc.NAME=V ...] [dec.NAME=V ...]
//!   n8vocoder-tool encode in.wav out.ambe [enc.NAME=V ...]      (9-byte DMR frames, aligned with the audio)
//!   n8vocoder-tool decode in.ambe out.wav [dec.NAME=V ...]
//!   n8vocoder-tool bench in.wav [rounds]
use n8vocoder::codec::{Ambe2Decoder, Ambe2Encoder, ENCODER_DELAY, FRAME9, SAMPLES};
use n8vocoder::wav::{read_all, read_wav, write_wav};
use std::fs::File;
use std::io::{BufWriter, Write};
use std::time::Instant;

fn die(msg: &str) -> ! {
    eprintln!("n8vocoder-tool: {msg}");
    std::process::exit(2)
}

fn options(args: &[String], enc: &mut Ambe2Encoder, dec: &mut Ambe2Decoder) {
    for a in args {
        let (k, v) = a.split_once('=').unwrap_or_else(|| die(&format!("Option ohne Wert: {a}")));
        let v: f64 = v.parse().unwrap_or_else(|_| die(&format!("keine Zahl: {a}")));
        let ok = if let Some(n) = k.strip_prefix("enc.") {
            enc.set_option(n, v)
        } else if let Some(n) = k.strip_prefix("dec.") {
            dec.set_option(n, v)
        } else {
            false
        };
        if !ok {
            die(&format!("unbekannte Option: {k}"));
        }
    }
}

fn load(path: &str) -> Vec<i16> {
    let data = read_all(File::open(path).unwrap_or_else(|e| die(&format!("{path}: {e}")))).unwrap();
    let (rate, s) = read_wav(&data).unwrap_or_else(|e| die(&format!("{path}: {e}")));
    if rate != 8000 {
        die(&format!("{path}: {rate} Hz – erwartet 8000 Hz"));
    }
    s
}

fn encode_all(enc: &mut Ambe2Encoder, pcm: &[i16]) -> Vec<[u8; FRAME9]> {
    let frames = pcm.len() / SAMPLES;
    let mut out = Vec::with_capacity(frames);
    let zero = [0i16; SAMPLES];
    for t in 0..frames + ENCODER_DELAY {
        let f = if t < frames { enc.encode9(&pcm[t * SAMPLES..(t + 1) * SAMPLES]) } else { enc.encode9(&zero) };
        if t >= ENCODER_DELAY {
            out.push(f);
        }
    }
    out
}

fn decode_all(dec: &mut Ambe2Decoder, frames: &[[u8; FRAME9]]) -> Vec<i16> {
    let mut out = Vec::with_capacity(frames.len() * SAMPLES);
    let mut pcm = [0i16; SAMPLES];
    for f in frames {
        dec.decode9(f, &mut pcm);
        out.extend_from_slice(&pcm);
    }
    out
}

fn save(path: &str, pcm: &[i16]) {
    let f = File::create(path).unwrap_or_else(|e| die(&format!("{path}: {e}")));
    write_wav(BufWriter::new(f), 8000, pcm).unwrap();
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        die("Aufruf: roundtrip|encode|decode|bench … (siehe Quelltext)");
    }
    let mut enc = Ambe2Encoder::new();
    let mut dec = Ambe2Decoder::new();
    match args[1].as_str() {
        "roundtrip" => {
            if args.len() < 4 {
                die("roundtrip in.wav out.wav [Optionen]");
            }
            options(&args[4..], &mut enc, &mut dec);
            let pcm = load(&args[2]);
            let frames = encode_all(&mut enc, &pcm);
            save(&args[3], &decode_all(&mut dec, &frames));
        }
        "encode" => {
            options(&args[4..], &mut enc, &mut dec);
            let pcm = load(&args[2]);
            let frames = encode_all(&mut enc, &pcm);
            let mut f = BufWriter::new(File::create(&args[3]).unwrap());
            for fr in frames {
                f.write_all(&fr).unwrap();
            }
        }
        "decode" => {
            options(&args[4..], &mut enc, &mut dec);
            let data = read_all(File::open(&args[2]).unwrap()).unwrap();
            let frames: Vec<[u8; FRAME9]> = data.chunks_exact(FRAME9).map(|c| c.try_into().unwrap()).collect();
            save(&args[3], &decode_all(&mut dec, &frames));
        }
        "bench" => {
            let pcm = load(&args[2]);
            let rounds: usize = args.get(3).and_then(|r| r.parse().ok()).unwrap_or(5);
            let frames = pcm.len() / SAMPLES * rounds;
            let t = Instant::now();
            let mut all = Vec::new();
            for _ in 0..rounds {
                let mut e = Ambe2Encoder::new();
                all = encode_all(&mut e, &pcm);
            }
            let te = t.elapsed().as_secs_f64();
            let t = Instant::now();
            for _ in 0..rounds {
                let mut d = Ambe2Decoder::new();
                decode_all(&mut d, &all);
            }
            let td = t.elapsed().as_secs_f64();
            println!(
                "{{\"frames\": {frames}, \"encode_us_per_frame\": {:.1}, \"decode_us_per_frame\": {:.1}}}",
                te * 1e6 / frames as f64,
                td * 1e6 / frames as f64
            );
        }
        _ => die("unbekannter Befehl"),
    }
}
