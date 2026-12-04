// Minimal lexer over a flat DFA table (UTF-32 table, input is an array of code points).
// The table was built with the error rule, so every position yields a token of length >= 1.
using System;
using System.Collections.Generic;
using System.Text;

static class Lexer
{
    static readonly int[] Dfa = {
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
    static (int Token, int Length) Match(int[] dfa, int[] text, int pos, bool atLineStart)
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

    // Code points [pos, pos + len) back to a string (non-scalar values become U+FFFD).
    static string Show(int[] text, int pos, int len)
    {
        var sb = new StringBuilder();
        for (int k = pos; k < pos + len; k++)
        {
            int c = text[k];
            sb.Append((c >= 0xD800 && c <= 0xDFFF) || c > 0x10FFFF || c < 0 ? "\uFFFD" : char.ConvertFromUtf32(c));
        }
        return sb.ToString();
    }

    static void Main()
    {
        Console.OutputEncoding = Encoding.UTF8;
        string source = "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n";
        var codePoints = new List<int>();
        foreach (Rune rune in source.EnumerateRunes()) codePoints.Add(rune.Value);
        int[] text = codePoints.ToArray();
        for (int pos = 0; pos < text.Length;)
        {
            bool atLineStart = pos == 0 || text[pos - 1] == Dfa[0];
            var (tok, len) = Match(Dfa, text, pos, atLineStart);
            if (tok != 5) Console.WriteLine($"{Names[tok],-9} " + Show(text, pos, len).Replace("\n", "\\n"));
            pos += len;
        }
    }
}
