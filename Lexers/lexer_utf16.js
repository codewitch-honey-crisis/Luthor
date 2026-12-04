// Minimal lexer over a flat DFA table (UTF-16 table, input is a JS string: one UTF-16 code unit per index).
// The table was built with the error rule, so every position yields a token of length >= 1.
"use strict";

const DFA = [
    10, -14, 28, 87, 0, 8, 173, 9, 10, 175, 11, 12, 173, 13, 13, 175,
    14, 31, 173, 32, 32, 175, 33, 34, 173, 35, 35, 184, 36, 39, 173, 40,
    43, 184, 44, 44, 173, 45, 45, 184, 46, 46, 173, 47, 47, 186, 48, 57,
    192, 58, 58, 173, 59, 59, 184, 60, 60, 173, 61, 61, 184, 62, 64, 173,
    65, 90, 197, 91, 94, 173, 95, 95, 197, 96, 96, 173, 97, 122, 197, 123,
    55295, 173, 55296, 56319, 210, 56320, 65535, 173, -16, 28, 0, 8, 86, 9, 10, 88,
    11, 12, 86, 13, 13, 88, 14, 31, 86, 32, 32, 88, 33, 34, 86, 35,
    35, 128, 36, 39, 86, 40, 43, 97, 44, 44, 86, 45, 45, 97, 46, 46,
    86, 47, 47, 99, 48, 57, 105, 58, 58, 86, 59, 59, 97, 60, 60, 86,
    61, 61, 97, 62, 64, 86, 65, 90, 110, 91, 94, 86, 95, 95, 110, 96,
    96, 86, 97, 122, 110, 123, 55295, 86, 55296, 56319, 123, 56320, 65535, 86, 1, 7,
    57, 5, 9, 10, 0, -14, 0, -33, 0, 1, 6, 41, 6, -43, 44, -48,
    59, 17, 4, 48, 57, 0, 73, 3, 48, 57, 0, 65, 90, 0, -96, 0,
    97, 122, 0, 17, 7, 56320, 57343, -37, 69, 6, 44, 0, 9, 58, 11, 55295,
    58, 55296, 56319, 72, 57344, 65535, 58, 88, 0, 41, 0, -43, 61, 43, 55295, 0,
    55296, 56319, 81, 57344, 65535, 0, 68, 70, 0, 9, 0, 11, 55295, 0, 55296, 56319,
    84, 57344, 65535, 0, 65, 0, 0, 9, 14, 11, 55295, 14, 55296, 56319, 28, 57344,
    65535, 14, 68, -14, 0, 9, 0, 11, 55295, 0, 55296, 56319, 14, 57344, 65535, 0,
    16, 56320, 57343, -14, 120, 0, 41, -61, -43, 0, 43, 46, -61, -48, 42, 48,
    55295, -61, 55296, 56319, 20, 57344, 65535, -61, 16, 56320, 57343, -81, 65, 2, 0, 9,
    -70, 11, 55295, -70, 55296, 56319, 14, 57344, 65535, -70, 16, 56320, 57343, -84, 1, 1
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
        if ((i === s.length || s.charCodeAt(i) === dfa[0]) && toEol !== -1) [count, acc, toBol, toEol, r] = header(dfa, state = toEol); // $
        if (acc !== -1) { accept = acc; length = i - pos; }
        if (i === s.length) break;
        const c = s.charCodeAt(i);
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

const text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
const s = text; // JS strings are already UTF-16
for (let pos = 0; pos < s.length;) {
    const atLineStart = pos === 0 || s.charCodeAt(pos - 1) === DFA[0];
    const [tok, len] = match(DFA, s, pos, atLineStart);
    if (tok !== 5) console.log(NAMES[tok].padEnd(9) + " " + s.slice(pos, pos + len).replaceAll("\n", "\\n"));
    pos += len;
}
