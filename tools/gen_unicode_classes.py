#!/usr/bin/env python3
"""Generates Luthor's Unicode character class tables from UnicodeData.txt.

Usage:
    python tools/gen_unicode_classes.py UnicodeData.txt [--cs FILE]... [--python FILE]...

  --cs FILE      write a C# UnicodeClasses.cs (Luthor/UnicodeClasses.cs, and Parsley's
                 LexGen/UnicodeClasses.cs, which is the same file)
  --python FILE  replace the block between "# BEGIN UNICODE CLASSES" and "# END UNICODE CLASSES"
                 in a luthor.py (the main one and the copies under PlatformIO/)

With neither option it prints a summary of the classes.

UnicodeData.txt comes from https://www.unicode.org/Public/UCD/latest/ucd/UnicodeData.txt (or
a numbered version under https://www.unicode.org/Public/). The tables are currently built from
Unicode 15.1, the same version RE/flex ships in its unicode/ folder.

The classes are defined as in RE/flex's Unicode mode (unicode/language_scripts.l,
unicode/letter_scripts.l and lib/unicode.cpp in RE/flex), quirks included:
  - C / Other is Cc and Cf only. Unassigned (Cn), private use (Co) and surrogates (Cs) are left
    out, and \\p{Cn}, \\p{Co}, \\p{Cs} don't exist.
  - Alpha is Ll and Lu only (no Lt, Lm or Lo), and Alnum is Alpha plus Nd.
  - Space is Zs plus \\t \\n \\v \\f \\r. Print is every code point except C and surrogates,
    and Graph is Print without Z.

Two dictionaries are written:
  Ranges  name -> flattened (lo, hi) pairs. These are the general categories and the few
          classes that aren't unions of them (ASCII, Space, Print, Graph, ...).
  Unions  name -> the names (keys of Ranges) and literal code points it is the union of. Each
          element is a Ranges key, a code point "U+0040" or a range "U+1369..U+1371".
The union classes (L, Letter, Alpha, Word, CsIdentifierStart, ...) cost no table space this way;
the builder merges their parts when a pattern uses one.
"""

import argparse
import re
import sys

MAX_CP = 0x10FFFF

# The general categories RE/flex has as \p{..}. Cn, Co and Cs are not among them.
CATEGORIES = [
    "Cc", "Cf",
    "Lu", "Ll", "Lt", "Lm", "Lo",
    "Mn", "Mc", "Me",
    "Nd", "Nl", "No",
    "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po",
    "Sm", "Sc", "Sk", "So",
    "Zs", "Zl", "Zp",
]

LONG_NAMES = {
    "Control": "Cc", "Format": "Cf",
    "Uppercase_Letter": "Lu", "Lowercase_Letter": "Ll", "Titlecase_Letter": "Lt",
    "Modifier_Letter": "Lm", "Other_Letter": "Lo",
    "Non_Spacing_Mark": "Mn", "Spacing_Combining_Mark": "Mc", "Enclosing_Mark": "Me",
    "Decimal_Digit_Number": "Nd", "Letter_Number": "Nl", "Other_Number": "No",
    "Connector_Punctuation": "Pc", "Dash_Punctuation": "Pd", "Open_Punctuation": "Ps",
    "Close_Punctuation": "Pe", "Initial_Punctuation": "Pi", "Final_Punctuation": "Pf",
    "Other_Punctuation": "Po",
    "Math_Symbol": "Sm", "Currency_Symbol": "Sc", "Modifier_Symbol": "Sk", "Other_Symbol": "So",
    "Space_Separator": "Zs", "Line_Separator": "Zl", "Paragraph_Separator": "Zp",
}

C = ["Cc", "Cf"]
L_AMP = ["Lu", "Ll", "Lt"]
L = L_AMP + ["Lm", "Lo"]
M = ["Mn", "Mc", "Me"]
N = ["Nd", "Nl", "No"]
P = ["Pd", "Ps", "Pe", "Pi", "Pf", "Pc", "Po"]
S = ["Sm", "Sc", "Sk", "So"]
Z = ["Zs", "Zl", "Zp"]

# RE/flex's IdentifierIgnorable: U+0000-U+0008, U+000E-U+001B, U+007F-U+009F
IDENTIFIER_IGNORABLE = ["U+0000..U+0008", "U+000E..U+001B", "U+007F..U+009F"]


def unions():
    """name -> parts, in the order they're written out."""
    u = {}
    # the POSIX names, as RE/flex defines them in Unicode mode
    u["Alnum"] = ["Ll", "Lu", "Nd"]
    u["Alpha"] = ["Ll", "Lu"]
    u["Cntrl"] = C
    u["Digit"] = ["Nd"]
    u["Lower"] = ["Ll"]
    u["Punct"] = P
    u["Upper"] = ["Lu"]
    u["Word"] = L + ["Nd", "Pc"]
    # the major categories and their long names
    for short, long_, parts in (("C", "Other", C), ("L", "Letter", L), ("M", "Mark", M),
                                ("N", "Number", N), ("P", "Punctuation", P), ("S", "Symbol", S),
                                ("Z", "Separator", Z)):
        u[short] = parts
        u[long_] = parts
    u["L&"] = L_AMP
    for long_, short in LONG_NAMES.items():
        u[long_] = [short]
    # identifier classes
    u["IdentifierIgnorable"] = IDENTIFIER_IGNORABLE
    u["UnicodeIdentifierStart"] = L + ["Nl"]
    u["UnicodeIdentifierPart"] = L + ["Nl", "Pc", "Mn", "Mc", "Nd", "Cf"] + IDENTIFIER_IGNORABLE
    u["JavaIdentifierStart"] = L + ["Nl", "Sc", "Pc"]
    u["JavaIdentifierPart"] = L + ["Nl", "Sc", "Pc", "Mn", "Mc", "Nd", "Cf"] + IDENTIFIER_IGNORABLE
    u["CsIdentifierStart"] = L + ["Nl", "Pc", "U+0040"]
    u["CsIdentifierPart"] = L + ["Nl", "Pc", "Mn", "Mc", "Nd", "Cf"]
    # Python 3 identifiers include Other_ID_Start and Other_ID_Continue
    u["PythonIdentifierStart"] = L + ["Nl", "U+1885..U+1886", "U+2118", "U+212E", "U+309B..U+309C"]
    u["PythonIdentifierPart"] = L + ["Nl", "Pc", "Mn", "Mc", "Nd",
                                     "U+00B7", "U+0387", "U+1369..U+1371", "U+19DA"]
    return u


# ----------------------------------------------------------------------------- ranges

def normalize(rs):
    out = []
    for lo, hi in sorted(rs):
        if out and lo <= out[-1][1] + 1:
            if hi > out[-1][1]:
                out[-1] = (out[-1][0], hi)
        else:
            out.append((lo, hi))
    return out


def subtract(a, b):
    """a minus b, both normalized."""
    out = []
    for lo, hi in a:
        for blo, bhi in b:
            if bhi < lo or blo > hi:
                continue
            if blo > lo:
                out.append((lo, blo - 1))
            lo = bhi + 1
            if lo > hi:
                break
        if lo <= hi:
            out.append((lo, hi))
    return out


def read_categories(path):
    """general category -> normalized ranges, from UnicodeData.txt (First/Last pairs expanded)."""
    cats = {}
    first = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            fields = line.split(";")
            cp, name, gc = int(fields[0], 16), fields[1], fields[2]
            if name.endswith(", First>"):
                first = cp
                continue
            lo = first if name.endswith(", Last>") else cp
            first = None
            cats.setdefault(gc, []).append((lo, cp))
    return {k: normalize(v) for k, v in cats.items()}


def parse_part(part):
    m = re.fullmatch(r"U\+([0-9A-F]{4,6})(?:\.\.U\+([0-9A-F]{4,6}))?", part)
    if not m:
        return None
    lo = int(m.group(1), 16)
    return (lo, int(m.group(2), 16) if m.group(2) else lo)


def resolve(name, ranges, u):
    """The normalized ranges of any class name (for the summary and for checking)."""
    if name in ranges:
        return ranges[name]
    rs = []
    for part in u[name]:
        lit = parse_part(part)
        rs.extend([lit] if lit else ranges[part])
    return normalize(rs)


def build(path):
    cats = read_categories(path)
    ranges = {}
    c = normalize(cats.get("Cc", []) + cats.get("Cf", []))
    z = normalize(cats.get("Zs", []) + cats.get("Zl", []) + cats.get("Zp", []))
    unicode_ = [(0, 0xD7FF), (0xE000, MAX_CP)]
    ranges["ASCII"] = [(0, 0x7F)]
    ranges["Unicode"] = unicode_
    ranges["Non_ASCII_Unicode"] = [(0x80, 0xD7FF), (0xE000, MAX_CP)]
    ranges["Space"] = normalize(cats.get("Zs", []) + [(0x09, 0x0D)])
    ranges["Print"] = subtract(unicode_, c)
    ranges["Graph"] = subtract(ranges["Print"], z)
    for gc in CATEGORIES:
        ranges[gc] = cats.get(gc, [])
    u = unions()
    for name, parts in u.items():
        assert name not in ranges, name
        for part in parts:
            assert parse_part(part) or part in ranges, (name, part)
    return ranges, u


# ----------------------------------------------------------------------------- output

def count(rs):
    return sum(hi - lo + 1 for lo, hi in rs)


def flat_lines(rs, indent):
    vals = [v for r in rs for v in r]
    return [indent + "".join(f"{v}, " for v in vals[k:k + 16]).rstrip() for k in range(0, len(vals), 16)]


HEADER = ("Unicode-mode character classes, defined as in RE/flex's Unicode mode.",
          "Ranges: name -> sorted, non-overlapping (lo, hi) codepoint pairs, flattened.",
          "Unions: name -> the Ranges names and literal code points (\"U+0040\", \"U+1369..U+1371\")",
          "it is the union of.")


def write_cs(path, ranges, u, version):
    out = ["﻿// <auto-generated/> by tools/gen_unicode_classes.py from UnicodeData.txt"
           f"{version}. Do not edit."]
    out += ["// " + h for h in HEADER]
    out += ["", "using System.Collections.Generic;", "", "namespace Luthor", "{",
            "    internal static class UnicodeClasses", "    {",
            "        internal static readonly Dictionary<string, int[]> Ranges = new Dictionary<string, int[]>",
            "        {"]
    for name, rs in ranges.items():
        out.append(f"            // {name}: {count(rs)} code points in {len(rs)} ranges")
        out.append(f"            [\"{name}\"] = new int[]")
        out.append("            {")
        out += flat_lines(rs, "                ")
        out.append("            },")
    out += ["        };", "",
            "        internal static readonly Dictionary<string, string[]> Unions = new Dictionary<string, string[]>",
            "        {"]
    for name, parts in u.items():
        out.append(f"            [\"{name}\"] = new[] {{ " + ", ".join(f"\"{p}\"" for p in parts) + " },")
    out += ["        };", "    }", "}", ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))


BEGIN = "# BEGIN UNICODE CLASSES"
END = "# END UNICODE CLASSES"


def write_python(path, ranges, u, version):
    block = [f"{BEGIN} (generated by tools/gen_unicode_classes.py --python from UnicodeData.txt"
             f"{version}; do not edit)"]
    block += ["# " + h for h in HEADER]
    block.append("_UNICODE_CLASSES = {")
    for name, rs in ranges.items():
        block.append(f"    # {name}: {count(rs)} code points in {len(rs)} ranges")
        block.append(f"    \"{name}\": (")
        block += flat_lines(rs, "        ")
        block.append("    ),")
    block.append("}")
    block.append("")
    block.append("_UNICODE_UNIONS = {")
    for name, parts in u.items():
        block.append(f"    \"{name}\": (" + ", ".join(f"\"{p}\"" for p in parts) + ",),")
    block.append("}")
    block.append(END)
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    b, e = text.find(BEGIN), text.find(END)
    if b < 0 or e < 0:
        sys.exit(f"{path}: no {BEGIN} / {END} block")
    text = text[:b] + "\n".join(block) + text[e + len(END):]
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("unicode_data", help="path to UnicodeData.txt")
    ap.add_argument("--cs", action="append", default=[], help="C# UnicodeClasses.cs to write")
    ap.add_argument("--python", action="append", default=[], help="luthor.py whose table block to replace")
    ap.add_argument("--unicode-version", default="15.1", help="version noted in the header (default 15.1)")
    args = ap.parse_args(argv)
    ranges, u = build(args.unicode_data)
    version = f" (Unicode {args.unicode_version})" if args.unicode_version else ""
    for p in args.cs:
        write_cs(p, ranges, u, version)
    for p in args.python:
        write_python(p, ranges, u, version)
    if not args.cs and not args.python:
        for name in list(ranges) + list(u):
            rs = resolve(name, ranges, u)
            print(f"{name}: {count(rs)} code points in {len(rs)} ranges")
        print(f"stored: {sum(len(r) for r in ranges.values())} ranges in {len(ranges)} tables, "
              f"{len(u)} unions")


if __name__ == "__main__":
    main(sys.argv[1:])
