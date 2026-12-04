// Minimal lexer over a flat DFA table (UTF-32 table, input is code points).
// The table was built with the error rule, so every position yields a token of length >= 1.

const DFA: &[i32] = &[
    10, -14, 26, 81, 0, 8, 161, 9, 10, 163, 11, 12, 161, 13, 13, 163,
    14, 31, 161, 32, 32, 163, 33, 34, 161, 35, 35, 172, 36, 39, 161, 40,
    43, 172, 44, 44, 161, 45, 45, 172, 46, 46, 161, 47, 47, 174, 48, 57,
    180, 58, 58, 161, 59, 59, 172, 60, 60, 161, 61, 61, 172, 62, 64, 161,
    65, 90, 185, 91, 94, 161, 95, 95, 185, 96, 96, 161, 97, 122, 185, 123,
    2147483647, 161, -16, 26, 0, 8, 80, 9, 10, 82, 11, 12, 80, 13, 13, 82,
    14, 31, 80, 32, 32, 82, 33, 34, 80, 35, 35, 117, 36, 39, 80, 40,
    43, 91, 44, 44, 80, 45, 45, 91, 46, 46, 80, 47, 47, 93, 48, 57,
    99, 58, 58, 80, 59, 59, 91, 60, 60, 80, 61, 61, 91, 62, 64, 80,
    65, 90, 104, 91, 94, 80, 95, 95, 104, 96, 96, 80, 97, 122, 104, 123,
    2147483647, 80, 1, 7, 57, 5, 9, 10, 0, -14, 0, -33, 0, 1, 6, 41,
    6, -43, 33, -48, 42, 17, 4, 48, 57, 0, 73, 3, 48, 57, 0, 65,
    90, 0, -96, 0, 97, 122, 0, 37, 6, 26, 0, 9, 34, 11, 1114111, 34,
    56, 0, 41, 0, -43, 33, 43, 1114111, 0, 36, 38, 0, 9, 0, 11, 1114111,
    0, 33, 0, 0, 9, 8, 11, 1114111, 8, 36, -8, 0, 9, 0, 11, 1114111,
    0, 88, 0, 41, -33, -43, 0, 43, 46, -33, -48, 22, 48, 1114111, -33, 33,
    2, 0, 9, -38, 11, 1114111, -38, 1, 1
];

const NAMES: [&str; 8] = ["directive", "block", "line", "ident", "number", "ws", "op", "error"]; // "error": the built-in error rule

/// Longest match at the start of `s`. Returns (token id or -1, length).
/// Decodes the header of the state at offset s: (range count, accept, bol, eol, offset of the
/// first range). Jumps are stored relative to the state they leave from; -1 means none.
fn header(dfa: &[i32], s: usize) -> (i32, i32, i32, i32, usize) {
    let h = dfa[s];
    let mut p = s + 1;
    let mut next = || { p += 1; dfa[p - 1] };
    let count = if h >= 0 { h >> 4 } else { next() }; // h < 0: the range count follows
    let accept = if h & 1 != 0 { next() } else { -1 };
    let bol = if h & 2 != 0 { s as i32 + next() } else { -1 };
    let eol = if h & 4 != 0 { s as i32 + next() } else { -1 };
    (count, accept, bol, eol, p)
}

fn match_at(dfa: &[i32], s: &[u32], at_line_start: bool) -> (i32, usize) {
    let (mut state, mut accept, mut len, mut i, mut bol) = (1usize, -1i32, 0usize, 0usize, at_line_start);
    loop {
        let (mut count, mut acc, to_bol, mut to_eol, mut r) = header(dfa, state);
        if bol && to_bol != -1 {                                                        // ^
            state = to_bol as usize;
            (count, acc, _, to_eol, r) = header(dfa, state);
        }
        if (i == s.len() || s[i] as i32 == dfa[0]) && to_eol != -1 {                    // $
            state = to_eol as usize;
            (count, acc, _, _, r) = header(dfa, state);
        }
        if acc != -1 { accept = acc; len = i; }
        if i == s.len() { break; }
        // Clamp: values above i32::MAX would wrap negative and match no range; the table's
        // error range ends at i32::MAX, so clamping makes them error tokens like 0x110000..
        let c = s[i].min(i32::MAX as u32) as i32;
        let mut next = -1;
        for _ in 0..count { // sorted: min, max, delta or -(c + 1), delta
            let mut lo = dfa[r];
            r += 1;
            let hi;
            if lo < 0 { lo = -lo - 1; hi = lo; } else { hi = dfa[r]; r += 1; }
            if c < lo { break; }
            if c <= hi { next = state as i32 + dfa[r]; break; }
            r += 1;
        }
        if next == -1 { break; }
        state = next as usize;
        bol = c == dfa[0];
        i += 1;
    }
    (accept, len)
}

fn show(units: &[u32]) -> String {
    units.iter().map(|&c| char::from_u32(c).unwrap_or('\u{FFFD}')).collect::<String>().replace('\n', "\\n")
}

fn main() {
    let text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
    let s: Vec<u32> = text.chars().map(|c| c as u32).collect();
    let mut pos = 0;
    while pos < s.len() {
        let at_line_start = pos == 0 || s[pos - 1] as i32 == DFA[0];
        let (tok, len) = match_at(DFA, &s[pos..], at_line_start);
        if tok != 5 {
            println!("{:<9} {}", NAMES[tok as usize], show(&s[pos..pos + len]));
        }
        pos += len;
    }
}
