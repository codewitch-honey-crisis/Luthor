"""Tests for luthor.py's table formats: the compact format it writes by default and the legacy
format (--legacy). Run from the repository root with: python -m unittest discover Luthor.Tests

The golden tables are the same ones Luthor.Tests/Program.cs checks, so the C# and Python
compilers are held to identical output."""

import io
import os
import random
import re
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import luthor  # noqa: E402
from luthor import Builder, Compiler  # noqa: E402


def table(rules, encoding="UTF-8", error=False, legacy=False, unicode=False):
    if isinstance(rules, str):
        rules = [rules]
    return Compiler.compile(Builder.build(rules, error, unicode), encoding, legacy=legacy)


# ---------------------------------------------------------------------------- matchers

def header(dfa, s):
    h, p = dfa[s], s + 1
    if h >= 0:
        count = h >> 4
    else:
        count, p = dfa[p], p + 1
    accept = bol = eol = -1
    if h & 1:
        accept, p = dfa[p], p + 1
    if h & 2:
        bol, p = s + dfa[p], p + 1
    if h & 4:
        eol, p = s + dfa[p], p + 1
    return count, accept, bol, eol, p


def match(dfa, units, pos=0, at_line_start=True):
    state, accept, length, i, bol = 1, -1, 0, pos, at_line_start
    while True:
        count, acc, to_bol, to_eol, r = header(dfa, state)
        if bol and to_bol != -1:
            state = to_bol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if (i == len(units) or units[i] == dfa[0]) and to_eol != -1:
            state = to_eol
            count, acc, to_bol, to_eol, r = header(dfa, state)
        if acc != -1:
            accept, length = acc, i - pos
        if i == len(units):
            break
        c, nxt = units[i], -1
        for _ in range(count):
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


def match_legacy(dfa, units, pos=0, at_line_start=True):
    state, accept, length, i, bol = 1, -1, 0, pos, at_line_start
    while True:
        if bol and dfa[state + 1] != -1:
            state = dfa[state + 1]
        if (i == len(units) or units[i] == dfa[0]) and dfa[state + 2] != -1:
            state = dfa[state + 2]
        if dfa[state] != -1:
            accept, length = dfa[state], i - pos
        if i == len(units):
            break
        c, nxt, r = units[i], -1, state + 4
        for _ in range(dfa[state + 3]):
            if c < dfa[r]:
                break
            if c <= dfa[r + 1]:
                nxt = dfa[r + 2]
                break
            r += 3
        if nxt == -1:
            break
        state, bol, i = nxt, c == dfa[0], i + 1
    return accept, length


def tokens(dfa, units, matcher):
    out, pos = [], 0
    while pos < len(units):
        ls = pos == 0 or units[pos - 1] == dfa[0]
        a = matcher(dfa, units, pos, ls)
        b = matcher(dfa, units, pos, not ls)
        out.append((a, b))
        pos += max(a[1], 1)
    return out


def units_of(text, encoding):
    if encoding == "UTF-8":
        return list(text.encode("utf-8"))
    if encoding == "UTF-16":
        return list(memoryview(text.encode("utf-16-le", "surrogatepass")).cast("H"))
    if encoding == "UTF-32":
        return [ord(c) for c in text]
    return list(text.encode("latin1", "replace"))


# ---------------------------------------------------------------------------- structure

def decode_compact(test, dfa):
    """Decodes a compact table into {offset: (accept, bol, eol, ranges)}, checking its rules."""
    states, s = {}, Compiler.HEADER
    while s < len(dfa):
        h, p = dfa[s], s + 1
        flags = h & 15
        test.assertGreaterEqual(h, -16)
        if h >= 0:
            n = h >> 4
        else:
            n, p = dfa[p], p + 1
            test.assertGreater(n, Compiler.MAX_INLINE_COUNT)
        accept = bol = eol = -1
        if flags & 1:
            accept, p = dfa[p], p + 1
            test.assertGreaterEqual(accept, 0)
        if flags & 2:
            bol, p = s + dfa[p], p + 1
        if flags & 4:
            eol, p = s + dfa[p], p + 1
        compact = bool(flags & 8)
        if compact:
            test.assertLessEqual(n, Compiler.MAX_COMPACT_RANGES)
        ranges, single = [], False
        for _ in range(n):
            lo, p = dfa[p], p + 1
            if lo < 0:
                test.assertTrue(compact, "single-unit range without flag 8")
                lo = hi = -lo - 1
                single = True
            else:
                hi, p = dfa[p], p + 1
            test.assertLessEqual(lo, hi)
            if ranges:
                test.assertGreater(lo, ranges[-1][1])
            ranges.append((lo, hi, s + dfa[p]))
            p += 1
        if compact:
            test.assertTrue(single, "flag 8 without a single-unit range")
        states[s] = (accept, bol, eol, ranges)
        s = p
    test.assertEqual(len(dfa), s)
    for accept, bol, eol, ranges in states.values():
        for t in [bol, eol] + [r[2] for r in ranges]:
            if t != -1:
                test.assertIn(t, states)
    return states


def decode_legacy(dfa):
    states, s = {}, Compiler.HEADER
    while s < len(dfa):
        n = dfa[s + 3]
        ranges = [tuple(dfa[s + 4 + 3 * k: s + 7 + 3 * k]) for k in range(n)]
        states[s] = (dfa[s], dfa[s + 1], dfa[s + 2], ranges)
        s += 4 + 3 * n
    return states


RULE_SETS = {
    "c": [r"^#.*$", r"/\*(.|\n)*?\*/", r"//.*$", "[A-Za-z_][A-Za-z0-9_]*", "[0-9]+", r"[ \t\r\n]+", r"[-+*/=;#()]"],
    "routes": [r"\/", r"\/index\.html", r"\/api\/users", r"\/api\/users\/me", r"\/api\/items", r"\/api\/items\/count",
               r"\/favicon\.ico", r"\/style\/w3\.css", r"\/upload", r"\/settings", r"\/settings\/wifi", r"\/status", r"\/about"],
    "anchors": ["^#[a-z]*$", r"^[ \t]+", "[a-z]+$", "[a-z]+", r"\n"],
    "wide": ["[a-c]", "[e-g]", "[i-k]", "[m-o]", "[q-s]", "[u-w]", "[y-z]", "[A-C]", "[E-G]", "[I-K]", "[0-9]+"],
    "singles": ["a", "c", "e", "g", "i", "k", "m", "o", "q", "s", "u", "w", "[0-9]+"],
    "unicode": ["[[:alpha:]][[:alnum:]]*", "[[:space:]]+", r"\p{Upper}+x", "[^a-z]"],
    "lazy": ["a.*?b", "a.*b", "x(.|\n)*?y", r"[0-9]+(\.[0-9]+)?"],
}

INPUTS = [
    "#define X 1\nx = a1 + 42; /* héllo \U0001F600 */ y /* z */\n  # not a directive\n// bye ✓\n@ café `\n",
    "/api/users/me", "/api/users", "/index.html", "/", "/style/w3.css/x", "/settingsx", "/status\n/about",
    "#abc\n  #x\nabc\nab\n", "", "aaa bbb\n\n\n ccc", "acegikmoqsuw0123 bdfh", "a12b34b", "x..y..y", "3.14 2. .5",
    "ÀÉÎ 日本 \U0001F600",
]


def all_inputs():
    rnd = random.Random(1234)
    alphabet = "abcxyzAEK019 #/*\n\t.-_?;=éñ\U0001F600À"
    return INPUTS + ["".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 24))) for _ in range(60)]


# ---------------------------------------------------------------------------- tests

class GoldenTables(unittest.TestCase):
    """The README's examples, also checked by Luthor.Tests/Program.cs."""

    def test_identifier(self):
        self.assertEqual([10, 56, 65, 90, 9, -96, 9, 97, 122, 9, 73, 0, 48, 57, 0, 65, 90, 0, -96, 0, 97, 122, 0],
                         table("[A-Za-z_][A-Za-z0-9_]*"))

    def test_identifier_legacy(self):
        self.assertEqual([10, -1, -1, -1, 3, 65, 90, 14, 95, 95, 14, 97, 122, 14, 0, -1, -1, 4, 48, 57, 14, 65, 90, 14,
                          95, 95, 14, 97, 122, 14], table("[A-Za-z_][A-Za-z0-9_]*", legacy=True))

    def test_directive(self):
        self.assertEqual([10, 2, 2, 24, -36, 3, 20, 5, 97, 122, 0, 17, 0, 97, 122, -5], table("^#[a-z]*$"))

    def test_directive_legacy(self):
        self.assertEqual([10, -1, 5, -1, 0, -1, -1, -1, 1, 35, 35, 12, -1, -1, 19, 1, 97, 122, 12, 0, -1, -1, 1, 97, 122,
                          12], table("^#[a-z]*$", legacy=True))

    def test_lazy(self):
        self.assertEqual([10, 24, -98, 3, 72, 0, 9, 0, 11, 97, 0, -99, 12, 99, 1114111, 0, 1, 0],
                         table("a.*?b", "UTF-32"))


class Format(unittest.TestCase):
    def test_header_escape(self):
        dfa = table(RULE_SETS["wide"])
        self.assertLess(dfa[1], 0)
        self.assertEqual(dfa[1] & 15, dfa[1] + 16)
        self.assertEqual(11, dfa[2])
        self.assertEqual(8, Compiler.element_width(dfa))

    def test_many_single_ranges_stay_fixed(self):
        dfa = table(RULE_SETS["singles"])
        self.assertEqual(0, dfa[1] & Compiler.FLAG_COMPACT)
        self.assertEqual(13, dfa[2])
        self.assertEqual(1, match(dfa, [ord("c")])[0])
        self.assertEqual(-1, match(dfa, [ord("b")])[0])

    def test_element_width(self):
        self.assertEqual(8, Compiler.element_width([127, -128]))
        self.assertEqual(16, Compiler.element_width([0, -129]))
        self.assertEqual(16, Compiler.element_width([128]))
        self.assertEqual(32, Compiler.element_width([1, -32769]))
        self.assertEqual(32, Compiler.element_width([32768]))

    def test_routes_fit_int8(self):
        compact = table(RULE_SETS["routes"])
        legacy = table(RULE_SETS["routes"], legacy=True)
        self.assertEqual(8, Compiler.element_width(compact))
        self.assertEqual(16, Compiler.element_width(legacy))
        self.assertLess(len(compact), len(legacy))


class Equivalence(unittest.TestCase):
    """Compact and legacy tables describe the same automaton and tokenize everything the same."""

    def test_all(self):
        inputs = all_inputs()
        for name, rules in RULE_SETS.items():
            for enc in ("UTF-8", "UTF-16", "UTF-32", "latin1"):
                for error in (False, True):
                    for unicode in (False, True):
                        with self.subTest(rules=name, encoding=enc, error=error, unicode=unicode):
                            compact = table(rules, enc, error, False, unicode)
                            legacy = table(rules, enc, error, True, unicode)
                            a = sorted(decode_compact(self, compact).items())
                            b = sorted(decode_legacy(legacy).items())
                            self.assertEqual(len(b), len(a))
                            remap = {-1: -1}
                            remap.update({kb: ka for (ka, _), (kb, _) in zip(a, b)})
                            for (_, x), (_, y) in zip(a, b):
                                self.assertEqual(x, (y[0], remap[y[1]], remap[y[2]],
                                                     [(lo, hi, remap[t]) for lo, hi, t in y[3]]))
                            for text in inputs:
                                u = units_of(text, enc)
                                self.assertEqual(tokens(legacy, u, match_legacy), tokens(compact, u, match), text)


class Cli(unittest.TestCase):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            luthor.main(list(args))
        return out.getvalue(), err.getvalue()

    def numbers(self, text):
        return [int(x) for x in re.findall(r"-?\d+", text)]

    def test_default_is_compact(self):
        out, err = self.run_main("[A-Za-z_][A-Za-z0-9_]*", "-n")
        self.assertEqual(table("[A-Za-z_][A-Za-z0-9_]*"), self.numbers(out))
        self.assertIn("element width is 8 bits", err)
        self.assertNotIn("legacy", err)

    def test_legacy_option(self):
        for opt in ("--legacy", "-l"):
            out, err = self.run_main("[A-Za-z_][A-Za-z0-9_]*", "-n", opt)
            self.assertEqual(table("[A-Za-z_][A-Za-z0-9_]*", legacy=True), self.numbers(out))
            self.assertIn("legacy table format", err)

    def test_width_counts_negative_values(self):
        # compact tables can hold values below -128, which the width has to account for
        out, err = self.run_main("[Ā-Ȁ]x", "-n", "-e", "UTF-32")
        dfa = self.numbers(out)
        self.assertIn(f"element width is {Compiler.element_width(dfa)} bits", err)

    def test_usage_lists_legacy(self):
        _, err = self.run_main("-?")
        self.assertIn("--legacy", err)
        self.assertIn(luthor.__version__, err)


def accepts(dfa, cp):
    """Does a single-codepoint UTF-32 table accept exactly cp?"""
    return match(dfa, [cp]) == (0, 1)


def class_names():
    return list(luthor._UNICODE_CLASSES) + list(luthor._UNICODE_UNIONS)


class UnicodeCategories(unittest.TestCase):
    """RE/flex's Unicode categories: \\p{Lu}, \\p{Letter}, [[:L&:]], \\pL, ... in Unicode mode."""

    def test_every_class_matches_its_ranges(self):
        for name in class_names():
            want = luthor._unicode_class_ranges(name)
            samples = {0, 0x41, 0x61, 0x30, 0x5F, 0x40, 0x20, 0x7F, 0x80, 0xFFFF, 0x10000, 0x10FFFF}
            for lo, hi in want:
                samples.update((lo - 1, lo, hi, hi + 1))
            samples = [c for c in samples if 0 <= c <= 0x10FFFF and not 0xD800 <= c <= 0xDFFF]
            p = table("\\p{%s}" % name, "UTF-32", unicode=True)
            n = table("\\P{%s}" % name, "UTF-32", unicode=True)
            b = table("[[:%s:]]" % name, "UTF-32", unicode=True)
            for cp in samples:
                w = any(lo <= cp <= hi for lo, hi in want)
                self.assertEqual(accepts(p, cp), w, f"\\p{{{name}}} U+{cp:04X}")
                self.assertEqual(accepts(n, cp), not w, f"\\P{{{name}}} U+{cp:04X}")
                self.assertEqual(accepts(b, cp), w, f"[[:{name}:]] U+{cp:04X}")

    @unittest.skipUnless(__import__("unicodedata").unidata_version == "15.1.0",
                         "the tables are Unicode 15.1; this Python's unicodedata is another version")
    def test_categories_agree_with_unicodedata(self):
        import unicodedata
        by_cat = {}
        for cp in range(0x110000):
            by_cat.setdefault(unicodedata.category(chr(cp)), []).append(cp)
        for gc in ("Cc", "Cf", "Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Me", "Nd", "Nl", "No",
                   "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So", "Zs", "Zl", "Zp"):
            self.assertEqual(luthor._unicode_class_ranges(gc), luthor._normalize((c, c) for c in by_cat[gc]), gc)

    def test_spots(self):
        spots = [
            (r"\p{Lu}", 0x41, True), (r"\p{Lu}", 0x61, False), (r"\p{Lt}", 0x01C5, True),
            (r"\p{L&}", 0x01C5, True), (r"[[:alpha:]]", 0x01C5, False),  # Alpha is Ll|Lu only
            (r"\pL", 0x2EBF0, True), (r"\PL", 0x31, True), (r"\pN", 0x2167, True),
            (r"\p{Decimal_Digit_Number}", 0x2167, False), (r"\p{Z}", 0x09, False), (r"\p{Space}", 0x09, True),
            (r"\p{Other}", 0xE000, False), (r"\p{^Mn}", 0x0301, False), (r"[[:^Lu:]]", 0x41, False),
            (r"[[:lu:]]", 0x41, True), (r"\p{CsIdentifierStart}", 0x40, True),
            (r"\p{CsIdentifierPart}", 0x40, False), (r"\p{PythonIdentifierStart}", 0x2118, True),
            (r"\p{L}", 0x0378, False), (r"(?u:\p{Lu})", 0xC0, True),
        ]
        for pattern, cp, want in spots:
            unicode = not pattern.startswith("(?u")
            self.assertEqual(accepts(table(pattern, "UTF-32", unicode=unicode), cp), want, f"{pattern} U+{cp:04X}")

    def test_single_letter_form(self):
        for enc in ("UTF-8", "UTF-16", "UTF-32"):
            self.assertEqual(table(r"\pL+", enc, unicode=True), table(r"\p{L}+", enc, unicode=True), enc)

    def test_errors(self):
        for pattern, unicode, message in [
            (r"\p{Lu}", False, "needs Unicode mode"), (r"[[:Letter:]]", False, "needs Unicode mode"),
            (r"\pL", False, "needs Unicode mode"), (r"\p{Bogus}", True, "unknown class"),
            (r"[[:Bogus:]]", True, "unknown class"), (r"\p{Cn}", True, "unknown class"),
            (r"\pl", True, "expected {"), ("\\p", True, "expected {"),
        ]:
            with self.assertRaises(luthor.LuthorFormatError, msg=pattern) as cm:
                table(pattern, unicode=unicode)
            self.assertIn(message, str(cm.exception), pattern)

    def test_same_tables_as_csharp(self):
        """luthor.py and Luthor/UnicodeClasses.cs come from the same generator run."""
        with open(os.path.join(ROOT, "Luthor", "UnicodeClasses.cs"), encoding="utf-8-sig") as f:
            cs = f.read()
        for name, flat in luthor._UNICODE_CLASSES.items():
            m = re.search(r'\["%s"\] = new int\[\]\s*\{([^}]*)\}' % re.escape(name), cs)
            self.assertIsNotNone(m, name)
            self.assertEqual(tuple(int(v) for v in re.findall(r"\d+", m.group(1))), flat, name)
        for name, parts in luthor._UNICODE_UNIONS.items():
            m = re.search(r'\["%s"\] = new\[\] \{([^}]*)\}' % re.escape(name), cs)
            self.assertIsNotNone(m, name)
            self.assertEqual(tuple(re.findall(r'"([^"]*)"', m.group(1))), parts, name)


class Readme(unittest.TestCase):
    """The Python matcher printed in the README reads the tables luthor.py writes."""

    def test_readme_python_matcher(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        block = next(b for b in re.findall(r"```python\n(.*?)```", readme, re.S) if "def luthor_match" in b)
        ns = {}
        exec(block, ns)
        for name in ("c", "anchors", "wide", "lazy"):
            dfa = table(RULE_SETS[name], "UTF-32", error=True)
            for text in all_inputs():
                u = units_of(text, "UTF-32")
                self.assertEqual(tokens(dfa, u, match), tokens(dfa, u, ns["luthor_match"]), text)


if __name__ == "__main__":
    unittest.main()
