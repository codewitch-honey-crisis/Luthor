#include <Arduino.h>
#define DFA_TABLE_IMPLEMENTATION
#include "dfa_table.h"
/* Decodes the header of the state at offset s. Returns the offset of its first range.
   Jumps are stored relative to the state they leave from. */
static int header(const DFA_TYPE* dfa, int s, int* count, int* accept, int* bol, int* eol)
{
    int h = dfa[s], p = s + 1;
    *count = h >= 0 ? h >> 4 : dfa[p++];        /* h < 0: the range count follows */
    *accept = (h & 1) ? dfa[p++] : -1;
    *bol = (h & 2) ? s + dfa[p++] : -1;
    *eol = (h & 4) ? s + dfa[p++] : -1;
    return p;
}

/* Longest match at s[0..n). Returns the token id (-1 if none); *len gets the match length. */
static int match(const DFA_TYPE* dfa, const unsigned char* s, size_t n, int at_line_start, size_t* len)
{
    int state = 1, accept = -1, bol = at_line_start;
    size_t i = 0;
    *len = 0;
    for (;;) {
        int count, acc, to_bol, to_eol, r = header(dfa, state, &count, &acc, &to_bol, &to_eol);
        if (bol && to_bol != -1)                                                        /* ^ */
            r = header(dfa, state = to_bol, &count, &acc, &to_bol, &to_eol);
        if ((i == n || s[i] == dfa[0]) && to_eol != -1)                                 /* $ */
            r = header(dfa, state = to_eol, &count, &acc, &to_bol, &to_eol);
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


void setup() {
    Serial.begin(115200);
}

void loop() {
    const char* text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
    const unsigned char* s = (const unsigned char*)text;
    size_t n = strlen(text), pos = 0, len;
    char szbuf[16];
    while (pos < n) {
        int at_line_start = pos == 0 || s[pos - 1] == dfa[0];
        int tok = match(dfa, s + pos, n - pos, at_line_start, &len);
        sprintf(szbuf,"%02d",tok);
        Serial.print(szbuf);
        Serial.print(" at pos ");
        sprintf(szbuf,"%03d: ", pos);
        Serial.print(szbuf);
        char sztmp[2]={0};
        for (size_t k = pos; k < pos + len; k++)
            if (s[k] == '\n') Serial.print("\\n"); else { sztmp[0]=s[k]; Serial.print(sztmp);}
        Serial.println();
    
        pos += len;
    }
    delay(5000);
    Serial.println();
}
