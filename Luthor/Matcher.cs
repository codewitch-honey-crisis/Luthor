// Traversal of the flat int[] produced by Compiler. Works on any code-unit span:
// ReadOnlySpan<byte> for UTF-8 and single-byte encodings, ReadOnlySpan<char> for UTF-16,
// ReadOnlySpan<int> for UTF-32. Match reads the default (compact) format, MatchLegacy the
// format Compiler.Compile(..., legacy: true) makes.

using System;
using System.Numerics;

namespace Luthor;

internal static class Matcher
{
    // ---------------- compact format ----------------

    // The decoded header of the state at s. Ranges is the offset of its first range.
    private readonly struct State
    {
        public readonly int Accept, Bol, Eol, Count, Ranges;
        public readonly bool Compact;
        public State(int[] dfa, int s)
        {
            int h = dfa[s], p = s + 1;
            Count = h >= 0 ? h >> 4 : dfa[p++];
            Accept = (h & Compiler.FlagAccept) != 0 ? dfa[p++] : -1;
            Bol = (h & Compiler.FlagBol) != 0 ? s + dfa[p++] : -1;
            Eol = (h & Compiler.FlagEol) != 0 ? s + dfa[p++] : -1;
            Compact = (h & Compiler.FlagCompact) != 0;
            Ranges = p;
        }
    }

    // Next state offset for code unit c, or -1.
    private static int Next(int[] dfa, int s, in State st, int c)
    {
        int n = st.Count, b = st.Ranges;
        if (st.Compact || n <= 8)
        {
            for (int k = 0; k < n; k++)
            {
                int lo = dfa[b++], hi;
                if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[b++];   // a single code unit
                if (c < lo) return -1;               // ranges are sorted: no later one can match
                if (c <= hi) return s + dfa[b];
                b++;
            }
            return -1;
        }
        int l = 0, r = n - 1;                        // not compact: fixed (min, max, delta) ranges
        while (l <= r)
        {
            int mid = (l + r) >> 1, t = b + 3 * mid;
            if (c < dfa[t]) r = mid - 1;
            else if (c > dfa[t + 1]) l = mid + 1;
            else return s + dfa[t + 2];
        }
        return -1;
    }

    // Longest match at the start of input. Returns the rule index (-1 if none) and the
    // match length in code units. atLineStart: whether input[0] begins a line.
    internal static (int Accept, int Length) Match<T>(int[] dfa, ReadOnlySpan<T> input, bool atLineStart = true)
        where T : unmanaged, IBinaryInteger<T>
    {
        int newline = dfa[0];
        int s = Compiler.Header, accept = -1, length = 0, i = 0;
        bool bol = atLineStart;
        while (true)
        {
            var st = new State(dfa, s);
            if (bol && st.Bol >= 0) st = new State(dfa, s = st.Bol);                 // ^ edge
            bool eol = i == input.Length || int.CreateTruncating(input[i]) == newline;
            if (eol && st.Eol >= 0) st = new State(dfa, s = st.Eol);                 // $ edge
            if (st.Accept >= 0) { accept = st.Accept; length = i; }
            if (i == input.Length) break;
            int c = int.CreateTruncating(input[i]);
            s = Next(dfa, s, st, c);
            if (s < 0) break;
            i++;
            bol = c == newline;
        }
        return (accept, length);
    }

    // ---------------- legacy format ----------------

    private static int NextLegacy(int[] dfa, int state, int c)
    {
        int n = dfa[state + 3], b = state + 4;
        if (n <= 8)
        {
            for (int k = 0; k < n; k++, b += 3)
            {
                if (c < dfa[b]) return -1;          // ranges are sorted: no later one can match
                if (c <= dfa[b + 1]) return dfa[b + 2];
            }
            return -1;
        }
        int lo = 0, hi = n - 1;
        while (lo <= hi)
        {
            int mid = (lo + hi) >> 1, t = b + 3 * mid;
            if (c < dfa[t]) hi = mid - 1;
            else if (c > dfa[t + 1]) lo = mid + 1;
            else return dfa[t + 2];
        }
        return -1;
    }

    internal static (int Accept, int Length) MatchLegacy<T>(int[] dfa, ReadOnlySpan<T> input, bool atLineStart = true)
        where T : unmanaged, IBinaryInteger<T>
    {
        int newline = dfa[0];
        int s = Compiler.Header, accept = -1, length = 0, i = 0;
        bool bol = atLineStart;
        while (true)
        {
            if (bol && dfa[s + 1] >= 0) s = dfa[s + 1];                        // ^ edge
            bool eol = i == input.Length || int.CreateTruncating(input[i]) == newline;
            if (eol && dfa[s + 2] >= 0) s = dfa[s + 2];                        // $ edge
            if (dfa[s] >= 0) { accept = dfa[s]; length = i; }
            if (i == input.Length) break;
            int c = int.CreateTruncating(input[i]);
            s = NextLegacy(dfa, s, c);
            if (s < 0) break;
            i++;
            bol = c == newline;
        }
        return (accept, length);
    }
}
