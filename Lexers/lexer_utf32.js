// Minimal lexer over a flat DFA table (UTF-32 table, input is a Uint32Array of code points).
// The table was built with the error rule, so every position yields a token of length >= 1.
"use strict";

const DFA = [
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

const NAMES = ["directive", "block", "line", "ident", "number", "ws", "op", "error"]; // "error": the built-in error rule

// Longest match at s[pos..]. Returns [token id or -1, length].
// Decodes the header of the state at offset s: [range count, accept, bol, eol, offset of the
// first range]. Jumps are stored relative to the state they leave from.
function header(dfa, s) {
    const h = dfa[s];
    let p = s + 1;
    const count = h >= 0 ? h >> 4 : dfa[p++];   // h < 0: the range count follows
    const accept = (h & 1) ? dfa[p++] : -1;
    const bol = (h & 2) ? s + dfa[p++] : -1;
    const eol = (h & 4) ? s + dfa[p++] : -1;
    return [count, accept, bol, eol, p];
}

function match(dfa, s, pos, atLineStart) {
    let state = 1, accept = -1, length = 0, i = pos, bol = atLineStart;
    for (;;) {
        let [count, acc, toBol, toEol, r] = header(dfa, state);
        if (bol && toBol !== -1) [count, acc, toBol, toEol, r] = header(dfa, state = toBol);        // ^
        if ((i === s.length || s[i] === dfa[0]) && toEol !== -1) [count, acc, toBol, toEol, r] = header(dfa, state = toEol); // $
        if (acc !== -1) { accept = acc; length = i - pos; }
        if (i === s.length) break;
        // Clamp: the table's error range ends at 2^31-1, so larger Uint32 values would match
        // no range; clamping makes them error tokens like 0x110000.., same as C and Rust.
        const c = Math.min(s[i], 0x7FFFFFFF);
        let next = -1;
        for (let k = 0; k < count; k++) {         // sorted: min, max, delta or -(c + 1), delta
            let lo = dfa[r++], hi;
            if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[r++];
            if (c < lo) break;
            if (c <= hi) { next = state + dfa[r]; break; }
            r++;
        }
        if (next === -1) break;
        state = next;
        bol = c === dfa[0];
        i++;
    }
    return [accept, length];
}

// Code points back to a string; surrogates and values above U+10FFFF become U+FFFD.
const show = (units) => String.fromCodePoint(...Array.from(units, (c) => (c > 0x10FFFF || (c >= 0xD800 && c <= 0xDFFF) ? 0xFFFD : c)));

const text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
const s = Uint32Array.from(text, (ch) => ch.codePointAt(0)); // iterating a string yields code points
for (let pos = 0; pos < s.length;) {
    const atLineStart = pos === 0 || s[pos - 1] === DFA[0];
    const [tok, len] = match(DFA, s, pos, atLineStart);
    if (tok !== 5) console.log(NAMES[tok].padEnd(9) + " " + show(s.subarray(pos, pos + len)).replaceAll("\n", "\\n"));
    pos += len;
}
