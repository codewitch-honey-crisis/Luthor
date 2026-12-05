// Tests for the table formats: the compact format Luthor writes by default and the legacy format
// (--legacy). Run with `dotnet run --project Luthor.Tests`; the exit code is the number of failures.

using System.Text;
using Luthor;

static class Program
{
    static int failures, passed;

    static void Check(bool ok, string what)
    {
        if (ok) { passed++; return; }
        failures++;
        Console.WriteLine("FAIL: " + what);
    }

    static void Equal<T>(T expected, T actual, string what) =>
        Check(EqualityComparer<T>.Default.Equals(expected, actual), $"{what}: expected {expected}, got {actual}");

    static void Seq(int[] expected, int[] actual, string what) =>
        Check(expected.SequenceEqual(actual), $"{what}:\n  expected {string.Join(", ", expected)}\n  got      {string.Join(", ", actual)}");

    static int[] Table(string pattern, string encoding = "UTF-8", bool error = false, bool legacy = false, bool unicode = false) =>
        Compiler.Compile(Builder.Build(new[] { pattern }, error, unicode), encoding, legacy: legacy);

    static int[] Table(string[] rules, string encoding = "UTF-8", bool error = false, bool legacy = false, bool unicode = false) =>
        Compiler.Compile(Builder.Build(rules, error, unicode), encoding, legacy: legacy);

    // ------------------------------------------------------------------ rule sets
    static readonly (string Name, string[] Rules)[] RuleSets =
    {
        ("c", new[] { @"^#.*$", @"/\*(.|\n)*?\*/", @"//.*$", "[A-Za-z_][A-Za-z0-9_]*", "[0-9]+", @"[ \t\r\n]+", @"[-+*/=;#()]" }),
        ("routes", new[] { @"\/", @"\/index\.html", @"\/api\/users", @"\/api\/users\/me", @"\/api\/items", @"\/api\/items\/count",
            @"\/favicon\.ico", @"\/style\/w3\.css", @"\/upload", @"\/settings", @"\/settings\/wifi", @"\/status", @"\/about" }),
        ("anchors", new[] { "^#[a-z]*$", @"^[ \t]+", "[a-z]+$", "[a-z]+", @"\n" }),
        ("wide", new[] { "[a-c]", "[e-g]", "[i-k]", "[m-o]", "[q-s]", "[u-w]", "[y-z]", "[A-C]", "[E-G]", "[I-K]", "[0-9]+" }),
        ("singles", new[] { "a", "c", "e", "g", "i", "k", "m", "o", "q", "s", "u", "w", "[0-9]+" }),
        ("unicode", new[] { "[[:alpha:]][[:alnum:]]*", "[[:space:]]+", @"\p{Upper}+x", "[^a-z]" }),
        ("lazy", new[] { "a.*?b", "a.*b", "x(.|\n)*?y", "[0-9]+(\\.[0-9]+)?" }),
    };

    static readonly string[] Inputs =
    {
        "#define X 1\nx = a1 + 42; /* héllo 😀 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n",
        "/api/users/me", "/api/users", "/index.html", "/", "/style/w3.css/x", "/settingsx", "/status\n/about",
        "#abc\n  #x\nabc\nab\n", "", "aaa bbb\n\n\n ccc", "acegikmoqsuw0123 bdfh", "abcxyzAKEG90 ÄÖÜx ñ\t\r\n",
        "a12b34b", "x..y..y", "3.14 2. .5", "ÀÉÎ\u2028日本語 \U0001F600", "\uFFFF\uD800\uDC00",
    };

    static IEnumerable<string> AllInputs()
    {
        foreach (var s in Inputs) yield return s;
        var rnd = new Random(1234);
        const string alphabet = "abcxyzAEK019 #/*\n\t.-_?;=éñ😀À";
        for (int k = 0; k < 150; k++)
        {
            var sb = new StringBuilder();
            int n = rnd.Next(0, 24);
            for (int j = 0; j < n; j++)
            {
                int i = rnd.Next(alphabet.Length);
                if (char.IsHighSurrogate(alphabet[i])) sb.Append(alphabet, i, 2);
                else if (!char.IsLowSurrogate(alphabet[i])) sb.Append(alphabet[i]);
            }
            yield return sb.ToString();
        }
    }

    static int[] Units(string text, string encoding)
    {
        switch (encoding)
        {
            case "UTF-8": return Encoding.UTF8.GetBytes(text).Select(b => (int)b).ToArray();
            case "UTF-16": return text.Select(c => (int)c).ToArray();
            case "UTF-32":
                var res = new List<int>();
                for (int i = 0; i < text.Length; i++)
                {
                    if (char.IsSurrogatePair(text, i)) { res.Add(char.ConvertToUtf32(text, i)); i++; }
                    else res.Add(text[i]);
                }
                return res.ToArray();
            default: return Encoding.Latin1.GetBytes(text).Select(b => (int)b).ToArray();
        }
    }

    // Every token boundary the two matchers find over the whole input, with both line-start choices.
    static string Tokens(int[] dfa, int[] units, bool legacy)
    {
        var sb = new StringBuilder();
        int pos = 0;
        while (pos < units.Length)
        {
            bool ls = pos == 0 || units[pos - 1] == dfa[0];
            var (acc, len) = legacy ? Matcher.MatchLegacy<int>(dfa, units.AsSpan(pos), ls) : Matcher.Match<int>(dfa, units.AsSpan(pos), ls);
            var (acc2, len2) = legacy ? Matcher.MatchLegacy<int>(dfa, units.AsSpan(pos), !ls) : Matcher.Match<int>(dfa, units.AsSpan(pos), !ls);
            sb.Append(acc).Append(':').Append(len).Append('/').Append(acc2).Append(':').Append(len2).Append(' ');
            pos += Math.Max(len, 1);
        }
        return sb.ToString();
    }

    // ------------------------------------------------------------------ structure
    record DecodedState(int Accept, int Bol, int Eol, (int Lo, int Hi, int To)[] Ranges);

    // Decodes a compact table into states keyed by offset, checking the format's rules on the way.
    static Dictionary<int, DecodedState> DecodeCompact(int[] dfa, string what)
    {
        var states = new Dictionary<int, DecodedState>();
        int s = Compiler.Header;
        while (s < dfa.Length)
        {
            int h = dfa[s], p = s + 1, flags = h & 15;
            int n = h >= 0 ? h >> 4 : dfa[p++];
            if (h < 0) Check(n > Compiler.MaxInlineCount, $"{what}: state {s} escapes a count of {n}, which fits in the header");
            Check(h >= -16, $"{what}: state {s} has header {h} below -16");
            int accept = (flags & 1) != 0 ? dfa[p++] : -1;
            int bol = (flags & 2) != 0 ? s + dfa[p++] : -1;
            int eol = (flags & 4) != 0 ? s + dfa[p++] : -1;
            bool compact = (flags & 8) != 0;
            if (compact) Check(n <= Compiler.MaxCompactRanges, $"{what}: state {s} is compact with {n} ranges");
            Check(accept != -1 || (flags & 1) == 0, $"{what}: state {s} has an accept id of -1");
            var ranges = new (int, int, int)[n];
            bool single = false;
            for (int k = 0; k < n; k++)
            {
                int lo = dfa[p++], hi;
                if (lo < 0)
                {
                    Check(compact, $"{what}: state {s} has a single-unit range without flag 8");
                    lo = -lo - 1; hi = lo; single = true;
                }
                else hi = dfa[p++];
                Check(lo <= hi, $"{what}: state {s} range {k} is empty");
                if (k > 0) Check(lo > ranges[k - 1].Item2, $"{what}: state {s} ranges are not sorted or overlap");
                ranges[k] = (lo, hi, s + dfa[p++]);
            }
            if (compact) Check(single, $"{what}: state {s} has flag 8 but no single-unit range");
            states[s] = new DecodedState(accept, bol, eol, ranges);
            s = p;
        }
        Equal(dfa.Length, s, $"{what}: last state ends at the end of the table");
        foreach (var st in states.Values)
        {
            foreach (var t in st.Ranges.Select(r => r.To).Append(st.Bol).Append(st.Eol))
                if (t != -1) Check(states.ContainsKey(t), $"{what}: jump to {t}, which isn't the start of a state");
        }
        return states;
    }

    static Dictionary<int, DecodedState> DecodeLegacy(int[] dfa)
    {
        var states = new Dictionary<int, DecodedState>();
        for (int s = Compiler.Header; s < dfa.Length;)
        {
            int n = dfa[s + 3];
            var ranges = new (int, int, int)[n];
            for (int k = 0; k < n; k++) ranges[k] = (dfa[s + 4 + 3 * k], dfa[s + 5 + 3 * k], dfa[s + 6 + 3 * k]);
            states[s] = new DecodedState(dfa[s], dfa[s + 1], dfa[s + 2], ranges);
            s += 4 + 3 * n;
        }
        return states;
    }

    // The two tables describe the same automaton: states in the same order, same fields, same edges.
    static void SameAutomaton(int[] compact, int[] legacy, string what)
    {
        Equal(legacy[0], compact[0], $"{what}: newline");
        var a = DecodeCompact(compact, what).OrderBy(kv => kv.Key).ToList();
        var b = DecodeLegacy(legacy).OrderBy(kv => kv.Key).ToList();
        Equal(b.Count, a.Count, $"{what}: state count");
        if (a.Count != b.Count) return;
        var map = new Dictionary<int, int> { [-1] = -1 };
        for (int i = 0; i < a.Count; i++) map[b[i].Key] = a[i].Key;
        for (int i = 0; i < a.Count; i++)
        {
            var x = a[i].Value; var y = b[i].Value;
            bool same = x.Accept == y.Accept && x.Bol == map[y.Bol] && x.Eol == map[y.Eol] &&
                x.Ranges.SequenceEqual(y.Ranges.Select(r => (r.Lo, r.Hi, map[r.To])));
            Check(same, $"{what}: state {i} differs");
        }
    }

    // ------------------------------------------------------------------ tests
    static void GoldenTables()
    {
        // The README's examples. These pin the format down; luthor.py's tests check the same arrays.
        Seq(new[] { 10, 56, 65, 90, 9, -96, 9, 97, 122, 9, 73, 0, 48, 57, 0, 65, 90, 0, -96, 0, 97, 122, 0 },
            Table("[A-Za-z_][A-Za-z0-9_]*"), "identifier");
        Seq(new[] { 10, -1, -1, -1, 3, 65, 90, 14, 95, 95, 14, 97, 122, 14, 0, -1, -1, 4, 48, 57, 14, 65, 90, 14, 95, 95, 14, 97, 122, 14 },
            Table("[A-Za-z_][A-Za-z0-9_]*", legacy: true), "identifier, legacy");
        Seq(new[] { 10, 2, 2, 24, -36, 3, 20, 5, 97, 122, 0, 17, 0, 97, 122, -5 }, Table("^#[a-z]*$"), "directive");
        Seq(new[] { 10, -1, 5, -1, 0, -1, -1, -1, 1, 35, 35, 12, -1, -1, 19, 1, 97, 122, 12, 0, -1, -1, 1, 97, 122, 12 },
            Table("^#[a-z]*$", legacy: true), "directive, legacy");
        Seq(new[] { 10, 24, -98, 3, 72, 0, 9, 0, 11, 97, 0, -99, 12, 99, 1114111, 0, 1, 0 }, Table("a.*?b", "UTF-32"), "lazy");
    }

    static void HeaderEscape()
    {
        // 11 ranges out of the start state: more than fit in the header, and too many for flag 8.
        var dfa = Table(RuleSets.First(r => r.Name == "wide").Rules);
        Check(dfa[1] < 0, "wide: start state header is escaped");
        Equal(dfa[1] & 15, dfa[1] + 16, "wide: escaped header keeps the flags in its low bits");
        Equal(11, dfa[2], "wide: escaped range count");
        Equal(8, Compiler.ElementWidth(dfa), "wide: width");

        // 13 single-unit ranges: no compact ranges, so the state can be binary-searched.
        var singles = Table(RuleSets.First(r => r.Name == "singles").Rules);
        Equal(0, singles[1] & Compiler.FlagCompact, "singles: start state with 13 ranges isn't compact");
        Equal(13, singles[2], "singles: escaped range count");
        Equal(1, Matcher.Match<int>(singles, "c".Select(c => (int)c).ToArray()).Accept, "singles: binary search finds 'c'");
        Equal(11, Matcher.Match<int>(singles, "w".Select(c => (int)c).ToArray()).Accept, "singles: binary search finds 'w'");
        Equal(-1, Matcher.Match<int>(singles, "b".Select(c => (int)c).ToArray()).Accept, "singles: binary search misses 'b'");
    }

    static void Widths()
    {
        Equal(8, Compiler.ElementWidth(new[] { 127, -128 }), "width of 127, -128");
        Equal(16, Compiler.ElementWidth(new[] { 0, -129 }), "width of -129");
        Equal(16, Compiler.ElementWidth(new[] { 128 }), "width of 128");
        Equal(32, Compiler.ElementWidth(new[] { 1, -32769 }), "width of -32769");
        Equal(32, Compiler.ElementWidth(new[] { 32768 }), "width of 32768");

        // The point of the format: a small route table drops from int16 to int8.
        var routes = RuleSets.First(r => r.Name == "routes").Rules;
        var compact = Table(routes);
        var legacy = Table(routes, legacy: true);
        Equal(8, Compiler.ElementWidth(compact), "routes: compact width");
        Equal(16, Compiler.ElementWidth(legacy), "routes: legacy width");
        Check(compact.Length < legacy.Length, $"routes: compact table ({compact.Length}) is smaller than legacy ({legacy.Length})");
    }

    static void Equivalence()
    {
        var inputs = AllInputs().ToList();
        foreach (var (name, rules) in RuleSets)
            foreach (var enc in new[] { "UTF-8", "UTF-16", "UTF-32", "latin1" })
                foreach (bool error in new[] { false, true })
                    foreach (bool unicode in new[] { false, true })
                    {
                        string what = $"{name} {enc}{(error ? " error" : "")}{(unicode ? " unicode" : "")}";
                        int[] compact, legacy;
                        try
                        {
                            compact = Table(rules, enc, error, false, unicode);
                            legacy = Table(rules, enc, error, true, unicode);
                        }
                        catch (Exception ex) { Check(false, $"{what}: {ex.Message}"); continue; }
                        SameAutomaton(compact, legacy, what);
                        foreach (var text in inputs)
                        {
                            var units = Units(text, enc);
                            string a = Tokens(compact, units, false), b = Tokens(legacy, units, true);
                            if (a != b) { Check(false, $"{what}: tokens differ for {text}\n  compact {a}\n  legacy  {b}"); break; }
                            passed++;
                        }
                    }
    }

    static void GeneratorRuntime()
    {
        // LuthorShared.cs (emitted into every project that uses Luthor.Generator) reads UTF-16 tables.
        foreach (var (name, rules) in RuleSets)
        {
            var dfa = Table(rules, "UTF-16", error: true);
            foreach (var text in AllInputs())
            {
                var expected = new List<string>();
                int pos = 0;
                while (pos < text.Length)
                {
                    bool ls = pos == 0 || text[pos - 1] == dfa[0];
                    var (acc, len) = Matcher.Match<char>(dfa, text.AsSpan(pos), ls);
                    expected.Add($"{pos}:{acc}:{text.Substring(pos, len)}");
                    pos += Math.Max(len, 1);
                }
                var actual = LexerRuntime.Tokenize(dfa, text).Select(t => $"{t.Position}:{t.Symbol}:{t.Text}").ToList();
                if (!expected.SequenceEqual(actual))
                {
                    Check(false, $"generator runtime, {name}: tokens differ for {text}\n  {string.Join(" ", expected)}\n  {string.Join(" ", actual)}");
                    break;
                }
                passed++;
            }
        }
    }

    // ------------------------------------------------------------------ Unicode classes
    // The members of a Unicode-mode class, expanded straight from UnicodeClasses (independently of
    // Builder's lookup), as a sorted list of inclusive ranges.
    static List<(int Lo, int Hi)> Expected(string name)
    {
        var rs = new List<(int Lo, int Hi)>();
        if (UnicodeClasses.Ranges.TryGetValue(name, out var flat))
            for (int k = 0; k < flat.Length; k += 2) rs.Add((flat[k], flat[k + 1]));
        else
            foreach (var part in UnicodeClasses.Unions[name])
            {
                if (!part.StartsWith("U+")) { rs.AddRange(Expected(part)); continue; }
                var ends = part.Split("..");
                int lo = Convert.ToInt32(ends[0].Substring(2), 16);
                rs.Add((lo, ends.Length > 1 ? Convert.ToInt32(ends[1].Substring(2), 16) : lo));
            }
        rs.Sort();
        var merged = new List<(int Lo, int Hi)>();
        foreach (var r in rs)
            if (merged.Count > 0 && r.Lo <= merged[^1].Hi + 1) merged[^1] = (merged[^1].Lo, Math.Max(merged[^1].Hi, r.Hi));
            else merged.Add(r);
        return merged;
    }

    static bool In(List<(int Lo, int Hi)> rs, int cp) => rs.Any(r => cp >= r.Lo && cp <= r.Hi);

    // does a single-codepoint UTF-32 table accept exactly cp?
    static bool Accepts(int[] dfa, int cp)
    {
        var (acc, len) = Matcher.Match<int>(dfa, new[] { cp });
        return acc == 0 && len == 1;
    }

    static void UnicodeCategories()
    {
        // every class, in all three spellings, against the edges of its ranges
        foreach (var name in UnicodeClasses.Ranges.Keys.Concat(UnicodeClasses.Unions.Keys))
        {
            var want = Expected(name);
            var samples = new SortedSet<int> { 0, 'A', 'a', '0', '_', '@', ' ', 0x7F, 0x80, 0xFFFF, 0x10000, 0x10FFFF };
            foreach (var (lo, hi) in want) { samples.Add(lo); samples.Add(hi); samples.Add(lo - 1); samples.Add(hi + 1); }
            samples.RemoveWhere(cp => cp < 0 || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF));
            int[] p, n, b;
            try
            {
                p = Table($@"\p{{{name}}}", "UTF-32", unicode: true);
                n = Table($@"\P{{{name}}}", "UTF-32", unicode: true);
                b = Table($"[[:{name}:]]", "UTF-32", unicode: true);
            }
            catch (Exception ex) { Check(false, $"\\p{{{name}}}: {ex.Message}"); continue; }
            int bad = 0;
            foreach (int cp in samples)
            {
                bool w = In(want, cp);
                if (Accepts(p, cp) != w || Accepts(n, cp) == w || Accepts(b, cp) != w) bad++;
            }
            Check(bad == 0, $"\\p{{{name}}}: {bad} of {samples.Count} sample code points wrong");
        }

        // spot checks of the data, and RE/flex's quirks
        (string Pattern, int Cp, bool Match)[] spots =
        {
            (@"\p{Lu}", 'A', true), (@"\p{Lu}", 'a', false), (@"\p{Ll}", 0xE9, true), (@"\p{Lo}", 0x65E5, true),
            (@"\p{Lt}", 0x01C5, true), (@"\p{L&}", 0x01C5, true), (@"[[:alpha:]]", 0x01C5, false), // Alpha is Ll|Lu only
            (@"\p{Letter}", 0x65E5, true), (@"\pL", 0x2EBF0, true), (@"\PL", '1', true), (@"\pN", 0x2167, true),
            (@"\p{Nd}", 0x0663, true), (@"\p{Decimal_Digit_Number}", 0x2167, false), (@"\p{Sc}", 0x20AC, true),
            (@"\p{Zs}", 0x3000, true), (@"\p{Z}", '\t', false), (@"\p{Space}", '\t', true), (@"\p{Pi}", 0xAB, true),
            (@"\p{Other}", 0xE000, false), (@"\p{Cf}", 0xAD, true), (@"\p{Mn}", 0x0301, true), (@"\p{^Mn}", 0x0301, false),
            (@"[[:^Lu:]]", 'A', false), (@"[[:lu:]]", 'A', true), (@"[[:L&:]x]", 'x', true),
            (@"\p{CsIdentifierStart}", '@', true), (@"\p{CsIdentifierPart}", '@', false), (@"\p{JavaIdentifierStart}", '$', true),
            (@"\p{PythonIdentifierStart}", 0x2118, true), (@"\p{UnicodeIdentifierPart}", 0x01, true),
            (@"\p{Unicode}", 0x10FFFF, true), (@"\p{Non_ASCII_Unicode}", 'z', false), (@"\p{L}", 0x0378, false),
            (@"(?u:\p{Lu})", 0xC0, true),
        };
        foreach (var (pattern, cp, match) in spots)
        {
            bool unicode = !pattern.StartsWith("(?u");
            try { Equal(match, Accepts(Table(pattern, "UTF-32", unicode: unicode), cp), $"{pattern} on U+{cp:X4}"); }
            catch (Exception ex) { Check(false, $"{pattern}: {ex.Message}"); }
        }

        // \pL is \p{L} in every encoding
        foreach (var enc in new[] { "UTF-8", "UTF-16", "UTF-32" })
            Seq(Table(@"\p{L}+", enc, unicode: true), Table(@"\pL+", enc, unicode: true), $@"\pL+ = \p{{L}}+ in {enc}");

        // errors: Unicode categories need Unicode mode; unknown names stay unknown
        (string Pattern, bool Unicode, string Message)[] errors =
        {
            (@"\p{Lu}", false, "needs Unicode mode"), (@"[[:Letter:]]", false, "needs Unicode mode"), (@"\pL", false, "needs Unicode mode"),
            (@"\p{Bogus}", true, "unknown class"), (@"[[:Bogus:]]", true, "unknown class"), (@"\p{Cn}", true, "unknown class"),
            (@"\pl", true, "expected {"), (@"\p", true, "expected {"),
        };
        foreach (var (pattern, unicode, message) in errors)
        {
            string? got = null;
            try { Table(pattern, unicode: unicode); } catch (FormatException ex) { got = ex.Message; }
            Check(got != null && got.Contains(message), $"{pattern}{(unicode ? " (unicode)" : "")}: expected an error containing \"{message}\", got {got ?? "no error"}");
        }
        // the POSIX names still work without Unicode mode
        Equal(true, Accepts(Table(@"\p{Upper}", "UTF-32"), 'Q'), @"\p{Upper} without Unicode mode");
    }

    static int Main()
    {
        GoldenTables();
        HeaderEscape();
        Widths();
        Equivalence();
        GeneratorRuntime();
        UnicodeCategories();
        Console.WriteLine($"{passed} checks passed, {failures} failed");
        return failures;
    }
}
