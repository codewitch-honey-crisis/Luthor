# Minimal lexer over a flat DFA table (UTF-32 table, input is a str: one codepoint per character).
# The table was built with the error rule, so every position yields a token of length >= 1.

DFA = [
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


def match(dfa, text, pos, at_line_start):
    """Longest match at text[pos:]. Returns (token id or -1, length)."""
    state, accept, length, i, bol = 1, -1, 0, pos, at_line_start
    while True:
        count, acc, to_bol, to_eol, r = header(dfa, state)
        if bol and to_bol != -1:                                            # ^
            state = to_bol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if (i == len(text) or ord(text[i]) == dfa[0]) and to_eol != -1:     # $
            state = to_eol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if acc != -1:
            accept, length = acc, i - pos
        if i == len(text):
            break
        c, nxt = ord(text[i]), -1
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
        state, bol, i = nxt, ord(text[i]) == dfa[0], i + 1
    return accept, length

text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n"
pos = 0
while pos < len(text):
    at_line_start = pos == 0 or ord(text[pos - 1]) == DFA[0]
    tok, length = match(DFA, text, pos, at_line_start)
    if tok != 5:
        print(f"{NAMES[tok]:<9} " + text[pos:pos + length].replace("\n", "\\n"))
    pos += length