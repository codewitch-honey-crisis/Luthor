# Minimal lexer over a flat DFA table (UTF-16 table, input is a list of UTF-16 code units).
# The table was built with the error rule, so every position yields a token of length >= 1.

DFA = [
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
]

NAMES = ["directive", "block", "line", "ident", "number", "ws", "op", "error"]  # "error": the built-in error rule

def header(dfa, s):
    """Decodes the header of the state at offset s: (range count, accept, bol, eol, offset of
    the first range). Jumps are stored relative to the state they leave from."""
    h, p = dfa[s], s + 1
    if h >= 0:
        count = h >> 4
    else:                                   # the range count follows
        count, p = dfa[p], p + 1
    accept = bol = eol = -1
    if h & 1:
        accept, p = dfa[p], p + 1
    if h & 2:
        bol, p = s + dfa[p], p + 1
    if h & 4:
        eol, p = s + dfa[p], p + 1
    return count, accept, bol, eol, p


def match(dfa, units, pos, at_line_start):
    """Longest match at units[pos:]. Returns (token id or -1, length)."""
    state, accept, length, i, bol = 1, -1, 0, pos, at_line_start
    while True:
        count, acc, to_bol, to_eol, r = header(dfa, state)
        if bol and to_bol != -1:                                            # ^
            state = to_bol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if (i == len(units) or units[i] == dfa[0]) and to_eol != -1:        # $
            state = to_eol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if acc != -1:
            accept, length = acc, i - pos
        if i == len(units):
            break
        c, nxt = units[i], -1
        for _ in range(count):              # sorted: min, max, delta or -(c + 1), delta
            lo, r = dfa[r], r + 1
            if lo < 0:
                lo = hi = -lo - 1
            else:
                hi, r = dfa[r], r + 1
            if c < lo:
                break
            if c <= hi:
                nxt = state + dfa[r]
                break
            r += 1
        if nxt == -1:
            break
        state, bol, i = nxt, c == dfa[0], i + 1
    return accept, length

text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n"
raw = text.encode("utf-16-le")
units = [raw[k] | raw[k + 1] << 8 for k in range(0, len(raw), 2)]
pos = 0
while pos < len(units):
    at_line_start = pos == 0 or units[pos - 1] == DFA[0]
    tok, length = match(DFA, units, pos, at_line_start)
    if tok != 5:
        print(f"{NAMES[tok]:<9} " + raw[2 * pos:2 * (pos + length)].decode("utf-16-le", "replace").replace("\n", "\\n"))
    pos += length
