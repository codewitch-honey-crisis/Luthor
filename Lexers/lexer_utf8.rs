// Minimal lexer over a flat DFA table (UTF-8 table, input is bytes).
// The table was built with the error rule, so every position yields a token of length >= 1.

const DFA: &[i32] = &[
    10, -14, 35, 108, 0, 8, 215, 9, 10, 217, 11, 12, 215, 13, 13, 217,
    14, 31, 215, 32, 32, 217, 33, 34, 215, 35, 35, 226, 36, 39, 215, 40,
    43, 226, 44, 44, 215, 45, 45, 226, 46, 46, 215, 47, 47, 228, 48, 57,
    234, 58, 58, 215, 59, 59, 226, 60, 60, 215, 61, 61, 226, 62, 64, 215,
    65, 90, 239, 91, 94, 215, 95, 95, 239, 96, 96, 215, 97, 122, 239, 123,
    193, 215, 194, 223, 252, 224, 224, 257, 225, 236, 262, 237, 237, 267, 238, 239,
    262, 240, 240, 272, 241, 243, 277, 244, 244, 282, 245, 255, 215, -16, 35, 0,
    8, 107, 9, 10, 109, 11, 12, 107, 13, 13, 109, 14, 31, 107, 32, 32,
    109, 33, 34, 107, 35, 35, 179, 36, 39, 107, 40, 43, 118, 44, 44, 107,
    45, 45, 118, 46, 46, 107, 47, 47, 120, 48, 57, 126, 58, 58, 107, 59,
    59, 118, 60, 60, 107, 61, 61, 118, 62, 64, 107, 65, 90, 131, 91, 94,
    107, 95, 95, 131, 96, 96, 107, 97, 122, 131, 123, 193, 107, 194, 223, 144,
    224, 224, 149, 225, 236, 154, 237, 237, 159, 238, 239, 154, 240, 240, 164, 241,
    243, 169, 244, 244, 174, 245, 255, 107, 1, 7, 57, 5, 9, 10, 0, -14,
    0, -33, 0, 1, 6, 41, 6, -43, 93, -48, 128, 17, 4, 48, 57, 0,
    73, 3, 48, 57, 0, 65, 90, 0, -96, 0, 97, 122, 0, 17, 7, 128,
    191, -37, 17, 7, 160, 191, -5, 17, 7, 128, 191, -10, 17, 7, 128, 159,
    -15, 17, 7, 144, 191, -10, 17, 7, 128, 191, -15, 17, 7, 128, 143, -20,
    -11, 10, 6, 102, 0, 9, 135, 11, 127, 135, 194, 223, 168, 224, 224, 172,
    225, 236, 176, 237, 237, 180, 238, 239, 176, 240, 240, 184, 241, 243, 188, 244,
    244, 192, -16, 11, 0, 41, 0, 42, 42, 162, 43, 127, 0, 194, 223, 203,
    224, 224, 207, 225, 236, 211, 237, 237, 215, 238, 239, 211, 240, 240, 219, 241,
    243, 223, 244, 244, 227, -12, 10, 196, 0, 9, 0, 11, 127, 0, 194, 223,
    229, 224, 224, 233, 225, 236, 237, 237, 237, 241, 238, 239, 237, 240, 240, 245,
    241, 243, 249, 244, 244, 253, -15, 10, 0, 0, 9, 33, 11, 127, 33, 194,
    223, 66, 224, 224, 70, 225, 236, 74, 237, 237, 78, 238, 239, 74, 240, 240,
    82, 241, 243, 86, 244, 244, 90, -12, 10, -33, 0, 9, 0, 11, 127, 0,
    194, 223, 33, 224, 224, 37, 225, 236, 41, 237, 237, 45, 238, 239, 41, 240,
    240, 49, 241, 243, 53, 244, 244, 57, 16, 128, 191, -33, 16, 160, 191, -4,
    16, 128, 191, -8, 16, 128, 159, -12, 16, 144, 191, -8, 16, 128, 191, -12,
    16, 128, 143, -16, -16, 13, 0, 41, -162, 42, 42, 0, 43, 46, -162, 47,
    47, 130, 48, 127, -162, 194, 223, 41, 224, 224, 45, 225, 236, 49, 237, 237,
    53, 238, 239, 49, 240, 240, 57, 241, 243, 61, 244, 244, 65, 16, 128, 191,
    -203, 16, 160, 191, -4, 16, 128, 191, -8, 16, 128, 159, -12, 16, 144, 191,
    -8, 16, 128, 191, -12, 16, 128, 143, -16, -15, 10, 2, 0, 9, -196, 11,
    127, -196, 194, 223, 33, 224, 224, 37, 225, 236, 41, 237, 237, 45, 238, 239,
    41, 240, 240, 49, 241, 243, 53, 244, 244, 57, 16, 128, 191, -229, 16, 160,
    191, -4, 16, 128, 191, -8, 16, 128, 159, -12, 16, 144, 191, -8, 16, 128,
    191, -12, 16, 128, 143, -16, 1, 1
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

fn match_at(dfa: &[i32], s: &[u8], at_line_start: bool) -> (i32, usize) {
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
        let c = s[i] as i32;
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

fn show(units: &[u8]) -> String {
    String::from_utf8_lossy(units).into_owned().replace('\n', "\\n")
}

fn main() {
    let text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
    let s: &[u8] = text.as_bytes();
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
