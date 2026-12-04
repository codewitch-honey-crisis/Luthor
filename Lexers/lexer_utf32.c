/* Minimal lexer over a flat DFA table (UTF-32 table, input is code points).
   The table was built with the error rule, so every position yields a token of length >= 1.
   Needs C11 for U"" literals; output is written as UTF-8. */
#include <limits.h>
#include <stdio.h>
#include <uchar.h>

static const int dfa[] = {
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
static int match(const int* dfa, const char32_t* s, size_t n, int at_line_start, size_t* len)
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
        /* Clamp: values above INT_MAX would wrap negative and match no range; the table's
           error range ends at INT_MAX, so clamping makes them error tokens like 0x110000.. */
        int c = s[i] > INT_MAX ? INT_MAX : (int)s[i], next = -1;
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
    static const char32_t text[] = U"#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
    const char32_t* s = text;
    size_t n = sizeof text / sizeof text[0] - 1, pos = 0, len;
    while (pos < n) {
        int at_line_start = pos == 0 || (int)s[pos - 1] == dfa[0];
        int tok = match(dfa, s + pos, n - pos, at_line_start, &len);
        if (tok != 5) {
            printf("%-9s ", names[tok]);
            for (size_t k = pos; k < pos + len; k++) {
                unsigned long c = s[k];
                if ((c >= 0xD800 && c <= 0xDFFF) || c > 0x10FFFF) c = 0xFFFD;   /* not a scalar value */
                if (c == '\n') fputs("\\n", stdout); else put_utf8(c);
            }
            putchar('\n');
        }
        pos += len;
    }
    return 0;
}
