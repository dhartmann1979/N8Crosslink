//! n8vocoder-worker: the N8schicht-Vocoder as its own process for N8 Crosslink (replaces
//! `python -m n8crosslink.ambe_worker <lib>`; same frame protocol on stdin/stdout).
//!
//! Request/response: 1 byte command, 2 bytes length (big endian), payload.
//!   E  PCM 320 bytes (160 samples s16le)  -> 9 bytes AMBE+2 (DMR, with FEC)
//!   D  9 bytes AMBE+2                     -> 1 byte frame kind + 320 bytes PCM (0 voice/silence, 1 erased, 3 tone)
//!   R  "e" | "d" | "b"                    -> empty (new encoder / decoder / both)
//!   O  JSON {"enc": {...}, "dec": {...}}  -> JSON {"bad": [unknown options]}
//!   V  empty                              -> version text
//!   B  PCM n*320 bytes                    -> n*9 bytes (several frames at once)
//!   C  n*9 bytes                          -> n*(1 + 320) bytes
use n8vocoder::codec::{Ambe2Decoder, Ambe2Encoder};
use std::io::{self, Read, Write};

#[derive(Debug, Clone)]
enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    #[allow(dead_code)]
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

struct Parser<'a> {
    s: &'a [u8],
    i: usize,
}

impl<'a> Parser<'a> {
    fn ws(&mut self) {
        while self.i < self.s.len() && (self.s[self.i] as char).is_ascii_whitespace() {
            self.i += 1;
        }
    }
    fn value(&mut self) -> Option<Json> {
        self.ws();
        let c = *self.s.get(self.i)?;
        match c {
            b'{' => {
                self.i += 1;
                let mut v = Vec::new();
                loop {
                    self.ws();
                    if self.s.get(self.i) == Some(&b'}') {
                        self.i += 1;
                        return Some(Json::Obj(v));
                    }
                    let k = match self.value()? {
                        Json::Str(k) => k,
                        _ => return None,
                    };
                    self.ws();
                    if self.s.get(self.i) != Some(&b':') {
                        return None;
                    }
                    self.i += 1;
                    let x = self.value()?;
                    v.push((k, x));
                    self.ws();
                    match self.s.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b'}') => {}
                        _ => return None,
                    }
                }
            }
            b'[' => {
                self.i += 1;
                let mut v = Vec::new();
                loop {
                    self.ws();
                    if self.s.get(self.i) == Some(&b']') {
                        self.i += 1;
                        return Some(Json::Arr(v));
                    }
                    v.push(self.value()?);
                    self.ws();
                    match self.s.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b']') => {}
                        _ => return None,
                    }
                }
            }
            b'"' => {
                self.i += 1;
                let mut out = String::new();
                while self.i < self.s.len() {
                    let c = self.s[self.i];
                    self.i += 1;
                    match c {
                        b'"' => return Some(Json::Str(out)),
                        b'\\' => {
                            let e = *self.s.get(self.i)?;
                            self.i += 1;
                            match e {
                                b'n' => out.push('\n'),
                                b't' => out.push('\t'),
                                b'u' => {
                                    let h = std::str::from_utf8(self.s.get(self.i..self.i + 4)?).ok()?;
                                    self.i += 4;
                                    out.push(char::from_u32(u32::from_str_radix(h, 16).ok()?).unwrap_or('?'));
                                }
                                other => out.push(other as char),
                            }
                        }
                        _ => {
                            // UTF-8 bytes pass through
                            let start = self.i - 1;
                            let mut end = self.i;
                            while end < self.s.len() && self.s[end] & 0xc0 == 0x80 {
                                end += 1;
                            }
                            out.push_str(std::str::from_utf8(&self.s[start..end]).unwrap_or("?"));
                            self.i = end;
                        }
                    }
                }
                None
            }
            b't' if self.s[self.i..].starts_with(b"true") => {
                self.i += 4;
                Some(Json::Bool(true))
            }
            b'f' if self.s[self.i..].starts_with(b"false") => {
                self.i += 5;
                Some(Json::Bool(false))
            }
            b'n' if self.s[self.i..].starts_with(b"null") => {
                self.i += 4;
                Some(Json::Null)
            }
            _ => {
                let start = self.i;
                while self.i < self.s.len() && matches!(self.s[self.i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                    self.i += 1;
                }
                std::str::from_utf8(&self.s[start..self.i]).ok()?.parse::<f64>().ok().map(Json::Num)
            }
        }
    }
}

fn parse(s: &[u8]) -> Json {
    if s.iter().all(|c| c.is_ascii_whitespace()) {
        return Json::Obj(Vec::new());
    }
    Parser { s, i: 0 }.value().unwrap_or(Json::Obj(Vec::new()))
}

fn get<'a>(j: &'a Json, key: &str) -> Option<&'a Json> {
    match j {
        Json::Obj(v) => v.iter().find(|(k, _)| k == key).map(|(_, x)| x),
        _ => None,
    }
}

fn number(j: &Json) -> Option<f64> {
    match j {
        Json::Num(x) => Some(*x),
        Json::Bool(b) => Some(*b as i32 as f64),
        Json::Str(s) => s.trim().parse().ok(),
        _ => None,
    }
}

fn quote(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

struct Codec {
    enc: Ambe2Encoder,
    dec: Ambe2Decoder,
    enc_opts: Vec<(String, Json)>,
    dec_opts: Vec<(String, Json)>,
}

impl Codec {
    fn apply_enc(&mut self) -> Vec<String> {
        let mut bad = Vec::new();
        for (k, v) in &self.enc_opts {
            if !number(v).map(|x| self.enc.set_option(k, x)).unwrap_or(false) {
                bad.push(format!("enc.{k}"));
            }
        }
        bad
    }
    fn apply_dec(&mut self) -> Vec<String> {
        let mut bad = Vec::new();
        for (k, v) in &self.dec_opts {
            if !number(v).map(|x| self.dec.set_option(k, x)).unwrap_or(false) {
                bad.push(format!("dec.{k}"));
            }
        }
        bad
    }
    fn reset(&mut self, which: &str) {
        if which == "e" || which == "b" {
            self.enc = Ambe2Encoder::new();
            self.apply_enc();
        }
        if which == "d" || which == "b" {
            self.dec = Ambe2Decoder::new();
            self.apply_dec();
        }
    }
}

fn read_exact_or_eof<R: Read>(r: &mut R, buf: &mut [u8]) -> io::Result<bool> {
    let mut got = 0;
    while got < buf.len() {
        match r.read(&mut buf[got..]) {
            Ok(0) => return Ok(false),
            Ok(n) => got += n,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(e) => return Err(e),
        }
    }
    Ok(true)
}

fn pcm_of(data: &[u8]) -> [i16; 160] {
    let mut pcm = [0i16; 160];
    for (i, c) in data.chunks_exact(2).take(160).enumerate() {
        pcm[i] = i16::from_le_bytes([c[0], c[1]]);
    }
    pcm
}

extern "C" {
    fn signal(signum: i32, handler: usize) -> usize;
}

fn main() {
    // Rust's runtime catches SIGSEGV/SIGBUS (stack-overflow guard). Restore the default action so a
    // fault ends the process at once and the bridge records the signal (System → crashes).
    unsafe {
        signal(11, 0);
        signal(if cfg!(any(target_arch = "x86_64", target_arch = "aarch64", target_arch = "arm")) { 7 } else { 10 }, 0);
    }
    if std::env::args().any(|a| a == "--version" || a == "-V") {
        println!("{}", n8vocoder::ffi::VERSION.trim_end_matches('\0'));
        return;
    }
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut rd = stdin.lock();
    let mut wr = io::BufWriter::new(stdout.lock());
    let mut c = Codec { enc: Ambe2Encoder::new(), dec: Ambe2Decoder::new(), enc_opts: Vec::new(), dec_opts: Vec::new() };
    let mut hdr = [0u8; 3];
    let mut data = Vec::new();
    loop {
        match read_exact_or_eof(&mut rd, &mut hdr) {
            Ok(true) => {}
            _ => return,
        }
        let op = hdr[0];
        let n = u16::from_be_bytes([hdr[1], hdr[2]]) as usize;
        data.resize(n, 0);
        if n > 0 {
            match read_exact_or_eof(&mut rd, &mut data) {
                Ok(true) => {}
                _ => return,
            }
        }
        let out: Vec<u8> = match op {
            b'E' => {
                let mut padded = data.clone();
                padded.resize(320, 0);
                c.enc.encode9(&pcm_of(&padded)).to_vec()
            }
            b'B' => {
                let mut o = Vec::with_capacity(n / 320 * 9);
                for chunk in data.chunks_exact(320) {
                    o.extend_from_slice(&c.enc.encode9(&pcm_of(chunk)));
                }
                o
            }
            b'D' => {
                let mut f = data.clone();
                f.resize(9, 0);
                let mut pcm = [0i16; 160];
                let kind = c.dec.decode9(&f, &mut pcm);
                let mut o = Vec::with_capacity(321);
                o.push(kind as u8);
                for s in pcm {
                    o.extend_from_slice(&s.to_le_bytes());
                }
                o
            }
            b'C' => {
                let mut o = Vec::with_capacity(n / 9 * 321);
                for f in data.chunks_exact(9) {
                    let mut pcm = [0i16; 160];
                    let kind = c.dec.decode9(f, &mut pcm);
                    o.push(kind as u8);
                    for s in pcm {
                        o.extend_from_slice(&s.to_le_bytes());
                    }
                }
                o
            }
            b'R' => {
                let w = std::str::from_utf8(&data).unwrap_or("b");
                c.reset(if w.is_empty() { "b" } else { w });
                Vec::new()
            }
            b'O' => {
                let j = parse(&data);
                c.enc_opts = match get(&j, "enc") {
                    Some(Json::Obj(v)) => v.clone(),
                    _ => Vec::new(),
                };
                c.dec_opts = match get(&j, "dec") {
                    Some(Json::Obj(v)) => v.clone(),
                    _ => Vec::new(),
                };
                c.enc = Ambe2Encoder::new();
                c.dec = Ambe2Decoder::new();
                let mut bad = c.apply_enc();
                bad.extend(c.apply_dec());
                format!("{{\"bad\": [{}]}}", bad.iter().map(|b| quote(b)).collect::<Vec<_>>().join(", ")).into_bytes()
            }
            b'V' => n8vocoder::ffi::VERSION.trim_end_matches('\0').as_bytes().to_vec(),
            _ => Vec::new(),
        };
        let len = out.len().min(65535);
        if wr.write_all(&[op]).and_then(|_| wr.write_all(&(len as u16).to_be_bytes())).and_then(|_| wr.write_all(&out[..len])).and_then(|_| wr.flush()).is_err() {
            return;
        }
    }
}
