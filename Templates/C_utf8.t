#pragma once
#include <stdint.h>
#include <string.h>

/* Decodes the header of the state at offset s. Returns the offset of its first range.
   Jumps are stored relative to the state they leave from. */
static int %NAME%_header(const int%WIDTH%_t* dfa, int s, int* count, int* accept, int* bol, int* eol)
{
    int h = dfa[s], p = s + 1;
    *count = h >= 0 ? h >> 4 : dfa[p++];        /* h < 0: the range count follows */
    *accept = (h & 1) ? dfa[p++] : -1;
    *bol = (h & 2) ? s + dfa[p++] : -1;
    *eol = (h & 4) ? s + dfa[p++] : -1;
    return p;
}

static int %NAME%_match(const unsigned char* s, size_t n, int at_line_start, size_t* len)
{
    static const int%WIDTH%_t dfa[] = {
        %TABLE%
    };
    int state = 1, accept = -1, bol = at_line_start;
    size_t i = 0;
    *len = 0;
    for (;;) {
        int count, acc, to_bol, to_eol, r = %NAME%_header(dfa, state, &count, &acc, &to_bol, &to_eol);
        if (bol && to_bol != -1)                                                        /* ^ */
            r = %NAME%_header(dfa, state = to_bol, &count, &acc, &to_bol, &to_eol);
        if ((i == n || s[i] == dfa[0]) && to_eol != -1)                                 /* $ */
            r = %NAME%_header(dfa, state = to_eol, &count, &acc, &to_bol, &to_eol);
        if (acc != -1) { accept = acc; *len = i; }
        if (i == n) break;
        int c = s[i], next = -1;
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
