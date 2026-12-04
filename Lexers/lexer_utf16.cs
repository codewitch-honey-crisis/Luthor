// Minimal lexer over a flat DFA table (UTF-16 table, input is a string of UTF-16 chars).
// The table was built with the error rule, so every position yields a token of length >= 1.
using System;

static class Lexer
{
    static readonly int[] Dfa = {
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

    static readonly string[] Names = { "directive", "block", "line", "ident", "number", "ws", "op", "error" }; // "error": the built-in error rule

    // Decodes the header of the state at offset s. Returns the offset of its first range.
    // Jumps are stored relative to the state they leave from.
    static int Header(int[] dfa, int s, out int count, out int accept, out int bol, out int eol)
    {
        int h = dfa[s], p = s + 1;
        count = h >= 0 ? h >> 4 : dfa[p++];         // h < 0: the range count follows
        accept = (h & 1) != 0 ? dfa[p++] : -1;
        bol = (h & 2) != 0 ? s + dfa[p++] : -1;
        eol = (h & 4) != 0 ? s + dfa[p++] : -1;
        return p;
    }

    // Longest match at text[pos..]. Returns (token id or -1, length).
    static (int Token, int Length) Match(int[] dfa, string text, int pos, bool atLineStart)
    {
        int state = 1, accept = -1, length = 0, i = pos;
        bool bol = atLineStart;
        while (true)
        {
            int r = Header(dfa, state, out int count, out int acc, out int toBol, out int toEol);
            if (bol && toBol != -1)                                                         // ^
                r = Header(dfa, state = toBol, out count, out acc, out toBol, out toEol);
            if ((i == text.Length || text[i] == dfa[0]) && toEol != -1)                     // $
                r = Header(dfa, state = toEol, out count, out acc, out toBol, out toEol);
            if (acc != -1) { accept = acc; length = i - pos; }
            if (i == text.Length) break;
            int c = text[i], next = -1;
            for (int k = 0; k < count; k++)              // sorted: min, max, delta or -(c + 1), delta
            {
                int lo = dfa[r++], hi;
                if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[r++];
                if (c < lo) break;
                if (c <= hi) { next = state + dfa[r]; break; }
                r++;
            }
            if (next == -1) break;
            state = next;
            bol = c == dfa[0];
            i++;
        }
        return (accept, length);
    }

    static void Main()
    {
        Console.OutputEncoding = System.Text.Encoding.UTF8;
        string text = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
        for (int pos = 0; pos < text.Length;)
        {
            bool atLineStart = pos == 0 || text[pos - 1] == Dfa[0];
            var (tok, len) = Match(Dfa, text, pos, atLineStart);
            if (tok != 5) Console.WriteLine($"{Names[tok],-9} " + text.Substring(pos, len).Replace("\n", "\\n"));
            pos += len;
        }
    }
}