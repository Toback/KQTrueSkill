//! Formatting helpers that reproduce Python's output byte for byte.

use std::fmt::Write;

/// Python `repr(float)` (also what `str()`, `csv` and `json.dumps` emit).
pub fn repr(out: &mut String, x: f64) {
    if x.is_nan() {
        out.push_str("nan");
        return;
    }
    if x.is_infinite() {
        out.push_str(if x > 0.0 { "inf" } else { "-inf" });
        return;
    }
    if x == 0.0 {
        out.push_str(if x.is_sign_negative() { "-0.0" } else { "0.0" });
        return;
    }
    // Rust's `{:e}` gives the shortest round-trip digits, like Python's repr.
    // Format into a stack buffer to avoid allocating.
    let mut sb = StackBuf { buf: [0; 40], len: 0 };
    let _ = write!(sb, "{:e}", x);
    let s = std::str::from_utf8(&sb.buf[..sb.len]).unwrap();
    let (mant, exp) = s.split_once('e').unwrap();
    let exp: i32 = exp.parse().unwrap();
    let (neg, mant) = match mant.strip_prefix('-') {
        Some(m) => (true, m),
        None => (false, mant),
    };
    let mut db = [0u8; 20];
    let mut nd = 0usize;
    for &c in mant.as_bytes() {
        if c != b'.' {
            db[nd] = c;
            nd += 1;
        }
    }
    let digits = std::str::from_utf8(&db[..nd]).unwrap();
    let nd = nd as i32;
    if neg {
        out.push('-');
    }
    if (-4..16).contains(&exp) {
        if exp < 0 {
            out.push_str("0.");
            for _ in 0..(-exp - 1) {
                out.push('0');
            }
            out.push_str(digits);
        } else if exp + 1 >= nd {
            out.push_str(digits);
            for _ in 0..(exp + 1 - nd) {
                out.push('0');
            }
            out.push_str(".0");
        } else {
            let p = (exp + 1) as usize;
            out.push_str(&digits[..p]);
            out.push('.');
            out.push_str(&digits[p..]);
        }
    } else {
        out.push_str(&digits[..1]);
        if nd > 1 {
            out.push('.');
            out.push_str(&digits[1..]);
        }
        let _ = write!(out, "e{}{:02}", if exp < 0 { '-' } else { '+' }, exp.abs());
    }
}

struct StackBuf {
    buf: [u8; 40],
    len: usize,
}

impl std::fmt::Write for StackBuf {
    fn write_str(&mut self, s: &str) -> std::fmt::Result {
        let b = s.as_bytes();
        let end = self.len + b.len();
        if end > self.buf.len() {
            return Err(std::fmt::Error);
        }
        self.buf[self.len..end].copy_from_slice(b);
        self.len = end;
        Ok(())
    }
}

pub fn repr_s(x: f64) -> String {
    let mut s = String::new();
    repr(&mut s, x);
    s
}

/// `json.dumps(str)` with the default `ensure_ascii=True`.
pub fn json_str(out: &mut String, s: &str) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 || (c as u32) > 0x7e => {
                let mut buf = [0u16; 2];
                for u in c.encode_utf16(&mut buf) {
                    let _ = write!(out, "\\u{:04x}", u);
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

/// One field of a `csv.writer(..., quoting=QUOTE_MINIMAL)` row.
pub fn csv_field(out: &mut String, s: &str) {
    if s.contains([',', '"', '\r', '\n']) {
        out.push('"');
        out.push_str(&s.replace('"', "\"\""));
        out.push('"');
    } else {
        out.push_str(s);
    }
}

/// Python `'%.{D}f' % x`: exact decimal value of the double, rounded
/// half-to-even. Done in integer arithmetic; ~10x faster than `{:.3}`.
pub fn fixed<const D: u32>(out: &mut String, x: f64) {
    let a = x.abs();
    if !a.is_finite() || a >= 1e15 {
        let _ = write!(out, "{:.*}", D as usize, x);
        return;
    }
    let bits = a.to_bits();
    let exp_field = ((bits >> 52) & 0x7ff) as i32;
    let frac = bits & ((1u64 << 52) - 1);
    let (m, e) = if exp_field == 0 { (frac, -1074) } else { (frac | (1u64 << 52), exp_field - 1075) };
    let n = m as u128 * 10u128.pow(D);
    let q: u128 = if e >= 0 {
        n << e
    } else {
        let s = (-e) as u32;
        if s >= 127 {
            0 // value < 2^53 * 10^D / 2^127, far below half a unit
        } else {
            let q = n >> s;
            let rem = n & ((1u128 << s) - 1);
            let half = 1u128 << (s - 1);
            if rem > half || (rem == half && q & 1 == 1) {
                q + 1
            } else {
                q
            }
        }
    };
    if x.is_sign_negative() {
        out.push('-');
    }
    let scale = 10u128.pow(D);
    let mut ib = itoa_buf((q / scale) as u64);
    out.push_str(ib.as_str());
    if D > 0 {
        out.push('.');
        let f = (q % scale) as u64;
        let mut buf = [b'0'; 20];
        let mut v = f;
        for k in (0..D as usize).rev() {
            buf[k] = b'0' + (v % 10) as u8;
            v /= 10;
        }
        out.push_str(std::str::from_utf8(&buf[..D as usize]).unwrap());
    }
}

pub struct ItoaBuf {
    buf: [u8; 20],
    start: usize,
}

impl ItoaBuf {
    pub fn as_str(&mut self) -> &str {
        std::str::from_utf8(&self.buf[self.start..]).unwrap()
    }
}

pub fn itoa_buf(mut v: u64) -> ItoaBuf {
    let mut b = ItoaBuf { buf: [0; 20], start: 20 };
    loop {
        b.start -= 1;
        b.buf[b.start] = b'0' + (v % 10) as u8;
        v /= 10;
        if v == 0 {
            break;
        }
    }
    b
}

/// Minimal reader equivalent to `csv.reader(f, delimiter=',')` for our data
/// (quoted fields with doubled quotes; no embedded newlines needed).
pub fn parse_csv(text: &str) -> Vec<Vec<String>> {
    let mut rows = Vec::new();
    for line in text.split_inclusive('\n') {
        let line = line.strip_suffix('\n').unwrap_or(line);
        let line = line.strip_suffix('\r').unwrap_or(line);
        if line.is_empty() {
            rows.push(Vec::new());
            continue;
        }
        if !line.contains('"') {
            rows.push(line.split(',').map(str::to_string).collect());
            continue;
        }
        let mut row = Vec::new();
        let mut field = String::new();
        let mut in_quotes = false;
        let mut chars = line.chars().peekable();
        while let Some(c) = chars.next() {
            match (in_quotes, c) {
                (true, '"') if chars.peek() == Some(&'"') => {
                    chars.next();
                    field.push('"');
                }
                (true, '"') => in_quotes = false,
                (false, '"') => in_quotes = true,
                (false, ',') => row.push(std::mem::take(&mut field)),
                (_, c) => field.push(c),
            }
        }
        assert!(!in_quotes, "multi-line quoted CSV fields are not supported: {line:?}");
        row.push(field);
        rows.push(row);
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fixed_matches_std_formatting() {
        let mut seed = 0x2545F4914F6CDD1Du64;
        let mut vals = vec![0.0, -0.0, 0.0625, 0.0005, -0.0005, 0.0015, 2.5e-7, 1e14, 99.9995, 5e-324];
        for _ in 0..200_000 {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            let x = f64::from_bits(seed);
            if x.is_finite() && x.abs() < 1e15 {
                vals.push(x);
            }
            vals.push((seed % 2_000_000) as f64 / 8192.0 - 100.0);
        }
        for x in vals {
            let mut a = String::new();
            fixed::<3>(&mut a, x);
            assert_eq!(a, format!("{:.3}", x), "{x:e}");
            let mut b = String::new();
            fixed::<2>(&mut b, x);
            assert_eq!(b, format!("{:.2}", x), "{x:e}");
        }
    }

    #[test]
    fn repr_matches_python() {
        let cases = [
            (1.0, "1.0"), (0.1, "0.1"), (-2.5, "-2.5"), (1e16, "1e+16"), (1.5e16, "1.5e+16"),
            (123456789012345.6, "123456789012345.6"), (1e-4, "0.0001"), (1e-5, "1e-05"),
            (1.2345e-7, "1.2345e-07"), (19.037129240829177, "19.037129240829177"), (1e22, "1e+22"),
        ];
        for (x, want) in cases {
            assert_eq!(repr_s(x), want);
        }
    }

    #[test]
    fn csv_quotes() {
        let rows = parse_csv("a,\"b, c\",\"d \"\"e\"\"\"\r\nx,,y\n");
        assert_eq!(rows, vec![vec!["a", "b, c", "d \"e\""], vec!["x", "", "y"]]);
    }
}
