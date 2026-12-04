/* Minimal lexer over a flat DFA table (UTF-16 table, input is UTF-16 code units).
   The table was built with the error rule, so every position yields a token of length >= 1.
   Needs C11 for u"" literals; output is written as UTF-8. */
#include <stdio.h>
#include <uchar.h>

static const int dfa[] = {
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
};

static const char* names[] = { "directive", "block", "line", "ident", "number", "ws", "op", "error" }; /* "error": the built-in error rule */

/* Decodes the header of the state at offset s. Returns the offset of its first range.
   Jumps are stored relative to the state they leave from. */
static int header(const int* dfa, int s, int* count, int* accept, int* bol, int* eol)
{
    int h = dfa[s], p = s + 1;
    *count = h >= 0 ? h >> 4 : dfa[p++];        /* h < 0: the range count follows */
    *accept = (h & 1) ? dfa[p++] : -1;
    *bol = (h & 2) ? s + dfa[p++] : -1;
    *eol = (h & 4) ? s + dfa[p++] : -1;
    return p;
}

/* Longest match at s[0..n). Returns the token id (-1 if none); *len gets the match length. */
static int match(const int* dfa, const char16_t* s, size_t n, int at_line_start, size_t* len)
{
    int state = 1, accept = -1, bol = at_line_start;
    size_t i = 0;
    *len = 0;
    for (;;) {
        int count, acc, to_bol, to_eol, r = header(dfa, state, &count, &acc, &to_bol, &to_eol);
        if (bol && to_bol != -1)                                                        /* ^ */
            r = header(dfa, state = to_bol, &count, &acc, &to_bol, &to_eol);
        if ((i == n || (int)s[i] == dfa[0]) && to_eol != -1)                            /* $ */
            r = header(dfa, state = to_eol, &count, &acc, &to_bol, &to_eol);
        if (acc != -1) { accept = acc; *len = i; }
        if (i == n) break;
        int c = (int)s[i], next = -1;
        for (int k = 0; k < count; k++) {             /* sorted: min, max, delta or -(c + 1), delta */
            int lo = dfa[r++], hi;
            if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[r++];
            if (c < lo) break;
            if (c <= hi) { next = state + dfa[r]; break; }
            r++;
        }
        if (next == -1) break;
        state = next;
        bol = (c == dfa[0]);
        i++;
    }
    return accept;
}

/* Write one code point to stdout as UTF-8. */
static void put_utf8(unsigned long c)
{
    if (c < 0x80) {
        putchar((int)c);
    } else if (c < 0x800) {
        putchar((int)(0xC0 | (c >> 6)));
        putchar((int)(0x80 | (c & 0x3F)));
    } else if (c < 0x10000) {
        putchar((int)(0xE0 | (c >> 12)));
        putchar((int)(0x80 | ((c >> 6) & 0x3F)));
        putchar((int)(0x80 | (c & 0x3F)));
    } else {
        putchar((int)(0xF0 | (c >> 18)));
        putchar((int)(0x80 | ((c >> 12) & 0x3F)));
        putchar((int)(0x80 | ((c >> 6) & 0x3F)));
        putchar((int)(0x80 | (c & 0x3F)));
    }
}

int main(void)
{
    static const char16_t text[] = u"#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
    const char16_t* s = text;
    size_t n = sizeof text / sizeof text[0] - 1, pos = 0, len;
    while (pos < n) {
        int at_line_start = pos == 0 || (int)s[pos - 1] == dfa[0];
        int tok = match(dfa, s + pos, n - pos, at_line_start, &len);
        if (tok != 5) {
            printf("%-9s ", names[tok]);
            for (size_t k = pos; k < pos + len; k++) {
                unsigned long c = s[k];
                if (c >= 0xD800 && c <= 0xDBFF && k + 1 < pos + len && s[k + 1] >= 0xDC00 && s[k + 1] <= 0xDFFF)
                    c = 0x10000 + ((c - 0xD800) << 10) + (s[++k] - 0xDC00);  /* surrogate pair */
                else if (c >= 0xD800 && c <= 0xDFFF)
                    c = 0xFFFD;                                               /* lone surrogate */
                if (c == '\n') fputs("\\n", stdout); else put_utf8(c);
            }
            putchar('\n');
        }
        pos += len;
    }
    return 0;
}
