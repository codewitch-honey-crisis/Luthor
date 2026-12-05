# Luthor

A fast, compact lexer generator that produces simple integer arrays for efficient text matching in any programming language.

This project is a C# .NET 8.0 console application that can be installed as a global dotnet tool.
It also ships with luthor.py which is a pure Python implementation of the same algorithms, so you can use it without .NET.
For C# projects there is also **Luthor.Generator**, a NuGet package that builds the lexer at compile time from attributes on a partial class (see [Source Generator](#source-generator-luthorgenerator)).

**Key Features:**
- Direct-to-DFA conversion (no intermediate NFA)
- Partial lazy quantifier support (`??`, `*?`, `+?`) - all expressions are accepted but due to limitations of DFA traversal some complicated lazy matches may end up partly or entirely greedy.
- Unicode support (UTF-8, UTF-16, UTF-32)
- Compact array output suitable for embedded systems: relative jumps and variable-size states keep simple tables within `int8_t`
- Language-agnostic - use the arrays in C, C++, Rust, etc.
- C# source generator - declare rules as attributes and get a ready-to-use lexer class, with no build step to run by hand

## What Luthor Does

Luthor takes regular expressions or lexer grammars and converts them into simple integer arrays that can be embedded in any program. Instead of shipping a complex regex engine, you get a small array that can be walked with a simple matching loop.

**Example:** The pattern `[A-Za-z_][A-Za-z0-9_]*` becomes:
```c
int dfa[] = {10, -1, -1, -1, 3, 65, 90, 14, 95, 95, 14, 97, 122, 14, 0, -1, -1, 4, 48, 57, 14, 65, 90, 14, 95, 95, 14, 97, 122, 14};
```

## Technical Background

Luthor implements several advanced algorithms:

- Direct-to-DFA construction using the Aho-Sethi-Ullman algorithm (Dragon Book)
- Lazy matching using Dr. Robert van Engelen's algorithm from RE/FLEX
- Unicode range splitting for efficient multi-byte encoding support

## Acknowledgements

Special thanks to Dr. Robert van Engelen for his guidance on implementing lazy matching in pure DFA form.

## Quick Start

### Installation

```bash
dotnet tool install luthor-tool -g
```

### Basic Usage
```
# Single expression
luthor "[0-9]+"
```
### Lexer from file
```bash
luthor mylexer.lex
```

### Options

```
luthor <rules-file|pattern> [--encoding <encoding>] [--no-error] [--unicode] [--output <output-file>]
       [--template <template-file>] [--graph <graph-file>] [--vertical] [--dpi <dpi>] [--legacy]
```

| Option | Meaning |
|---|---|
| `-e`, `--encoding <encoding>` | Encoding of the generated table (default UTF-8) |
| `-n`, `--no-error` | Do not generate the [error rule](#the-error-rule) |
| `-u`, `--unicode` | Use Unicode definitions for [character classes](#character-classes), and allow Unicode categories such as `\p{L}` |
| `-o`, `--output <output-file>` | Write the output to a file instead of the console |
| `-t`, `--template <template-file>` | Wrap the table in a [template](#templates) |
| `-g`, `--graph <graph-file>` | Also write a DFA graph; the extension picks the format (`.dot`, `.png`, `.svg`, ...). Needs Graphviz on the PATH for anything but `.dot` |
| `-v`, `--vertical` | Lay the graph out top to bottom |
| `-d`, `--dpi <dpi>` | Graph resolution (default 300) |
| `-l`, `--legacy` | Write the table in the [legacy format](#legacy-format) of Luthor 6 and earlier |

`luthor.py` takes the same options: `python luthor.py mylexer.lex --unicode`.

The table is written as comma-separated integers, 16 to a line. Progress messages go to stderr, so only the table (or the filled-in template) reaches stdout or the output file. Output is UTF-8.

### Templates

A template is a text file that turns the bare table into ready-to-compile source. Luthor copies it to the output, replacing these placeholders:

| Placeholder | Replaced with |
|---|---|
| `%TABLE%` | The table, as comma-separated integers |
| `%NAME%` | The rules file name without its extension (`mylexer` for `mylexer.lex`), or `expression` for a single pattern |
| `%WIDTH%` | `8`, `16` or `32`: the smallest signed integer width that holds every element of the table |

For example, this template, saved as `c.tpl`:

```c
#include <stdint.h>

/* generated from %NAME% */
static const int%WIDTH%_t %NAME%_dfa[] = {%TABLE%};
```

With `luthor ident.lex -n -t c.tpl -o ident.h`, where `ident.lex` holds the single rule `[A-Za-z_][A-Za-z0-9_]*`, `ident.h` contains:

```c
#include <stdint.h>

/* generated from ident */
static const int8_t ident_dfa[] = {
10, 56, 65, 90, 9, -96, 9, 97, 122, 9, 73, 0, 48, 57, 0, 65, 
90, 0, -96, 0, 97, 122, 0
};
```

## Source Generator (Luthor.Generator)

Luthor.Generator is a Roslyn incremental source generator. You declare the rules as attributes on a partial class, and the compiler generates the DFA tables and a `Tokenize` method for you. The tables are rebuilt only when the rules change, and nothing extra ships with your app beyond the generated code.

### Installation

```bash
dotnet add package Luthor.Generator
```
The consuming project must target .NET 8 or later. The package is a development dependency: it runs at compile time and adds no runtime assembly to your output.

### Defining a lexer

Put `[Rule]` attributes on a `partial` class. Each rule has a name and a pattern; the name becomes a `public const int` symbol id on the class.

```csharp
using Luthor;

namespace Example;

[Rule("Directive",    @"^#[^\n]*")]
[Rule("LineComment",  @"//[^\n]*")]
[Rule("BlockComment", @"/\*(.|\n)*?\*/")]   // lazy: stops at the first */
[Rule("If",           "if", true)]           // true = literal, no regex metacharacters
[Rule("While",        "while", true)]
[Rule("Ident",        @"[a-zA-Z_][a-zA-Z0-9_]*")]
[Rule("Number",       @"[0-9]+(\.[0-9]+)?")]
[Rule("Ws",           @"[ \t\r\n]+")]
[Rule("Op",           @"[-+*/=<>!;,(){}]")]
partial class Lexer { }
```

- Rules are numbered in the order they are declared (0, 1, 2, ...), and the same priority applies as in a lexer file: when two rules match the same longest text, the earlier one wins. List keywords before `Ident`.
- Patterns use the same syntax as the command-line tool, including [character classes](#character-classes) such as `[[:digit:]]`, `[[:alpha:]_]` and `\p{Upper}`.
- The attributes live in namespace `Luthor` and are generated into your project, so there is nothing else to reference.
- Keep all the `[Rule]` attributes on one declaration of the class. If they are split across partial declarations, priority depends on file order.

### Using it

```csharp
foreach (var (pos, sym, text) in Lexer.Tokenize("while (x < 10) x = x + 1;"))
{
    if (sym == Lexer.Ws) continue;
    Console.WriteLine($"{pos}: {sym} '{text}'");
}

using var reader = File.OpenText("input.c");
foreach (var token in Lexer.Tokenize(reader)) { /* ... */ }
```

Every `Tokenize` overload returns `IEnumerable<(long Position, int Symbol, string Text)>` and works lazily. The `TextReader` and `Stream` overloads buffer only the current token, so large inputs don't need to fit in memory.

| Overload | Position is | Generated when |
|---|---|---|
| `Tokenize(string)` | char index | always |
| `Tokenize(TextReader)` | char offset | always |
| `Tokenize{Encoding}(byte[])` | byte offset | once per [`[LexerStream]`](#byte-and-stream-tokenizers) |
| `Tokenize{Encoding}(Stream)` | byte offset | once per [`[LexerStream]`](#byte-and-stream-tokenizers) |

### Options

Add a `[Lexer]` attribute to change the defaults:

```csharp
[Lexer(ErrorRule = true, Unicode = true)]
partial class Lexer { }
```

- **`Unicode`** (default `false`) switches the character classes to their Unicode definitions and turns on the Unicode categories such as `\p{L}` and `\p{Lu}` (see [Character classes](#character-classes)), the same as RE/flex's `%option unicode`. With it, `[[:alpha:]_][[:word:]]*` matches `café` and `Ωμέγα` as single identifiers.
- **`ErrorRule`** (default `true`) adds the [error rule](#the-error-rule) as a constant named `ERROR`, after the last rule. Every unit of input then lands in some token. With `ErrorRule = false`, input no rule matches comes back one code unit at a time with symbol `-1`.

The string and `TextReader` overloads always use a UTF-16 table, since .NET strings are UTF-16.

### Byte and stream tokenizers

To tokenize encoded bytes directly, add a `[LexerStream]` attribute for each encoding you need:

```csharp
[LexerStream(Encoding = "UTF-8")]
[LexerStream(Encoding = "UTF-16BE")]
[LexerStream(Encoding = "windows-1252")]
partial class Lexer { }

foreach (var token in Lexer.TokenizeUtf8(File.ReadAllBytes("input.c"))) { /* ... */ }
using var stream = File.OpenRead("legacy.txt");
foreach (var token in Lexer.TokenizeWindows1252(stream)) { /* ... */ }
```

Each one generates a `byte[]` and a `Stream` overload. These match directly on the encoded bytes without decoding them first, and skip a leading byte order mark. Accepted encodings:

- `UTF-8`
- `UTF-16`, `UTF-16LE` or `UTF-16BE` (`Unicode` is the same as `UTF-16LE`)
- `UTF-32`, `UTF-32LE` or `UTF-32BE`
- any single-byte code page, by name or number (`latin1`, `windows-1252`, `437`, ...)

Multi-byte code pages such as Shift-JIS are not supported.

**Method names.** The encoding name, as you wrote it, goes on the end of `Tokenize`:

| `Encoding` | Methods |
|---|---|
| `UTF-8` | `TokenizeUtf8` |
| `UTF-16` | `TokenizeUtf16` |
| `UTF-16BE` | `TokenizeUtf16BE` |
| `UTF-32LE` | `TokenizeUtf32LE` |
| `windows-1252` | `TokenizeWindows1252` |
| `iso-8859-1` | `TokenizeIso8859_1` |
| `437` | `TokenizeCp437` |

**One per encoding.** Declaring the same encoding twice is an error (LUTH010), even under different names. `UTF-16` and `UTF-16LE` are the same encoding, and so are `latin1`, `iso-8859-1` and `28591`.

**Shared tables.** A lexer never carries two identical tables. UTF-16LE and UTF-16BE both use the UTF-16 table that `Tokenize(string)` already has; only the byte order differs, and that is handled when reading the input. Other encodings get their own table, unless it comes out identical to one already generated. That always happens for UTF-32LE and UTF-32BE. It can also happen for two code pages that agree on every character your rules can match.

### Seeing the generated code

To write the generated files to disk, add this to the project file:

```xml
<PropertyGroup>
  <EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>
</PropertyGroup>
```

They appear under `obj/<Configuration>/<TargetFramework>/generated/Luthor.Generator/`. In Visual Studio you can also find them under **Dependencies → Analyzers → Luthor.Generator**.

There are two kinds of file:

- `LuthorShared.g.cs` is generated once per project. It holds the attributes and the matching code that every lexer in the project shares.
- `<Namespace>.<Class>.g.cs` is generated for each lexer. It holds the symbol constants, the DFA table(s) and the `Tokenize` methods.

### Diagnostics

Mistakes in the rules are reported as compiler errors and warnings on the attribute that caused them:

| Id | Severity | Meaning |
|---|---|---|
| LUTH001 | Error | The class isn't `partial` |
| LUTH002 | Error | A containing class isn't `partial` |
| LUTH003 | Error | A rule's name or pattern isn't a non-null constant string |
| LUTH004 | Error | Bad rule name: not a valid identifier, a duplicate, `ERROR` while the error rule is on, or a clash with the class name or a generated member |
| LUTH005 | Error | The pattern doesn't parse |
| LUTH006 | Warning | The rule can match the empty string (possibly only at `^` or `$`) |
| LUTH007 | Error | A `[LexerStream]` encoding isn't supported |
| LUTH008 | Error | Building the DFA failed for another reason |
| LUTH009 | Warning | Rules are split across partial declarations |
| LUTH010 | Error | Two `[LexerStream]` attributes name the same encoding, or would generate the same method name |
| LUTH011 | Error | A `[LexerStream]` has no `Encoding`, or it isn't a non-empty constant string |

## Lexer Input Format

### Single Expression

For a single regular expression, just provide the pattern:

```
luthor "if|while|for"
```

## Lexer Grammar
For a full lexer, create a text file with one rule per line, or empty or comment lines:

```
# C-like Language Lexer
# Comments start with # and must be the first non-whitespace character on the line. Blank lines are ignored.

# Keywords
if|while|for|int|void

# Identifiers  
[A-Za-z_][A-Za-z0-9_]*

# Integers (decimal and hex)
0x[0-9a-fA-F]+|[0-9]+

# C-style comments
/\*(.|\n)*?\*/

# Line comments  
//.*$

# Whitespace (usually ignored)
[ \t\n\r]+
```

### Rules:

- Each expression on its own line
- Comments: `#text` or `#` alone. 
- Accept IDs assigned by line order (0, 1, 2, ...)
- Supports POSIX character classes such as `[[:digit:]]` and `[[:alpha:]]`, and the equivalent `\p{Digit}` and `\p{Alpha}`, plus Unicode categories such as `\p{L}` and `\p{Lu}` in Unicode mode; see [Character classes](#character-classes)
- Lazy quantifiers: *?, +?, ??, {1,3}? (not quite POSIX due to DFA limitations)
- Inline modifiers such as `(?i)` for case-insensitive matching; see [Inline modifiers](#inline-modifiers)

### Character classes

Character classes follow RE/flex. There are 14 named classes. Each can be written inside a bracket list as `[[:name:]]`, or anywhere as `\p{Name}`:

| Bracket form | Escape form | ASCII definition | Unicode definition |
|---|---|---|---|
| `[[:alnum:]]` | `\p{Alnum}` | `[0-9A-Za-z]` | `Ll`, `Lu`, `Nd` |
| `[[:alpha:]]` | `\p{Alpha}` | `[A-Za-z]` | `Ll`, `Lu` |
| `[[:ascii:]]` | `\p{ASCII}` | U+0000–U+007F | same |
| `[[:blank:]]` | `\p{Blank}` | space and tab | same (ASCII) |
| `[[:cntrl:]]` | `\p{Cntrl}` | U+0000–U+001F, U+007F | `Cc`, `Cf` |
| `[[:digit:]]` | `\p{Digit}` | `[0-9]` | `Nd` |
| `[[:graph:]]` | `\p{Graph}` | U+0021–U+007E | everything except `Cc`, `Cf`, `Z` and surrogates |
| `[[:lower:]]` | `\p{Lower}` | `[a-z]` | `Ll` |
| `[[:print:]]` | `\p{Print}` | U+0020–U+007E | everything except `Cc`, `Cf` and surrogates |
| `[[:punct:]]` | `\p{Punct}` | ASCII punctuation | `P` |
| `[[:space:]]` | `\p{Space}` | `[\t\n\v\f\r ]` | `Zs` plus `[\t\n\v\f\r]` |
| `[[:upper:]]` | `\p{Upper}` | `[A-Z]` | `Lu` |
| `[[:word:]]` | `\p{Word}` | `[0-9A-Za-z_]` | `L`, `Nd`, `Pc` |
| `[[:xdigit:]]` | `\p{XDigit}` | `[0-9A-Fa-f]` | same (ASCII) |

- **ASCII is the default.** The Unicode definitions apply in Unicode mode, as with RE/flex's `%option unicode`. Turn it on with `--unicode` on the command line (both `luthor` and `luthor.py`), `[Lexer(Unicode = true)]` in the source generator, or `unicode: true` in `Builder.Build`. Unicode mode also makes `\d`, `\w` and `\s` match `\p{Digit}`, `\p{Word}` and `\p{Space}`.
- **Names in brackets:** the first letter can be either case, so `[[:alpha:]]` and `[[:Alpha:]]` are the same. `[[:ALPHA:]]` is an error.
- **Names in `\p{...}`:** these must be written exactly as in the table, so `\p{Alpha}` works but `\p{alpha}` doesn't.
- **Negation:** use `[[:^digit:]]`, `\P{Digit}`, `\p{^Digit}` or `[^[:digit:]]`.
- **Combining:** classes can be mixed with other items in a bracket list, as in `[[:alpha:]_]` or `[\p{Upper}\p{Digit}]`.
- **Outside brackets:** `[:alpha:]` on its own is an ordinary bracket list of the characters `:`, `a`, `l`, `p` and `h`, as in POSIX.

#### Unicode categories

In Unicode mode the Unicode general categories are available too, with the same names RE/flex uses. Like the classes above they can be written as `\p{Name}`, `\P{Name}`, `\p{^Name}` or `[[:Name:]]`, and a one-letter name can drop the braces (`\pL`, `\PN`). Using one outside Unicode mode is an error that says so.

| Short name | Long name | Matches |
|---|---|---|
| `L` | `Letter` | any letter: `Lu`, `Ll`, `Lt`, `Lm`, `Lo` |
| `L&` | | a cased letter: `Lu`, `Ll`, `Lt` |
| `Lu`, `Ll`, `Lt`, `Lm`, `Lo` | `Uppercase_Letter`, `Lowercase_Letter`, `Titlecase_Letter`, `Modifier_Letter`, `Other_Letter` | |
| `M` | `Mark` | `Mn`, `Mc`, `Me` |
| `Mn`, `Mc`, `Me` | `Non_Spacing_Mark`, `Spacing_Combining_Mark`, `Enclosing_Mark` | |
| `N` | `Number` | `Nd`, `Nl`, `No` |
| `Nd`, `Nl`, `No` | `Decimal_Digit_Number`, `Letter_Number`, `Other_Number` | |
| `P` | `Punctuation` | `Pc`, `Pd`, `Ps`, `Pe`, `Pi`, `Pf`, `Po` |
| `Pc`, `Pd`, `Ps`, `Pe`, `Pi`, `Pf`, `Po` | `Connector_Punctuation`, `Dash_Punctuation`, `Open_Punctuation`, `Close_Punctuation`, `Initial_Punctuation`, `Final_Punctuation`, `Other_Punctuation` | |
| `S` | `Symbol` | `Sm`, `Sc`, `Sk`, `So` |
| `Sm`, `Sc`, `Sk`, `So` | `Math_Symbol`, `Currency_Symbol`, `Modifier_Symbol`, `Other_Symbol` | |
| `Z` | `Separator` | `Zs`, `Zl`, `Zp` |
| `Zs`, `Zl`, `Zp` | `Space_Separator`, `Line_Separator`, `Paragraph_Separator` | |
| `C` | `Other` | `Cc` and `Cf` only, as in RE/flex: unassigned, private-use and surrogate code points aren't included |
| `Cc`, `Cf` | `Control`, `Format` | |

There are also these, again as RE/flex defines them:

| Name | Matches |
|---|---|
| `Unicode` | U+0000–U+10FFFF except surrogates |
| `Non_ASCII_Unicode` | U+0080–U+10FFFF except surrogates |
| `UnicodeIdentifierStart`, `UnicodeIdentifierPart` | Unicode identifier characters |
| `IdentifierIgnorable` | U+0000–U+0008, U+000E–U+001B, U+007F–U+009F |
| `CsIdentifierStart`, `CsIdentifierPart` | C# identifier characters (`Start` includes `@`) |
| `JavaIdentifierStart`, `JavaIdentifierPart` | Java identifier characters |
| `PythonIdentifierStart`, `PythonIdentifierPart` | Python 3 identifier characters |

For example, `\p{CsIdentifierStart}\p{CsIdentifierPart}*` matches C# identifiers and `[\p{L}_][\p{L}\p{Nd}_]*` matches identifiers in any script. The data is Unicode 15.1, the version RE/flex ships. RE/flex's script and block names (`\p{Greek}`, `\p{IsCyrillic}`, ...) aren't supported. Category names aren't Unicode-mode replacements for the POSIX names: `[[:alpha:]]` is still only `Ll` and `Lu`, so use `\p{L}` for every letter.

The tables are generated by `tools/gen_unicode_classes.py` from the Unicode Character Database's `UnicodeData.txt`; run it with no options for a summary, or see the comment at its top to regenerate `Luthor/UnicodeClasses.cs` and the copies of the table in `luthor.py`.

### Inline modifiers

Patterns can turn RE/flex's mode modifiers on and off from inside the expression. This works the same in `luthor`, `luthor.py` and the source generator.

| Modifier | Effect |
|---|---|
| `i` | Case-insensitive. Folds ASCII letters only, unless Unicode mode is on, in which case all Unicode case pairs are folded (`é`/`É`, `σ`/`Σ`/`ς`, `k`/`K`/`K` Kelvin sign) |
| `s` | Dot-all: `.` also matches `\n` |
| `x` | Free-spacing: whitespace and `#` comments (to the end of the line) are ignored, except inside `[...]` and after `\`. Use `[ ]` or `\ ` to match a space |
| `q` | Quotation: `"..."` is a literal string, as in Flex. `\"` is a quote, other escapes such as `\n` and `\x41` work as usual |
| `u` | Unicode mode for [character classes](#character-classes) and for `i`. `(?-u)` turns it off where `--unicode` turned it on |
| `m` | Accepted for compatibility. `^` and `$` always match at line boundaries in Luthor, so `(?m)` changes nothing and `(?-m)` is an error |

The forms are:

- `(?flags)` sets the flags for the rest of the enclosing group, or the rest of the rule at the top level. `a(?i)b` matches `ab` and `aB`, and `(a(?i)b)c` does not fold the `c`.
- `(?flags:X)` sets the flags for `X` only. `(?i:select)` matches the keyword in any case.
- `(?-flags)` and `(?flags-flags:X)` turn flags off, e.g. `(?i)select(?-i:_ID)`.
- `(?:X)` is a plain non-capturing group, as before.

Modifiers never carry over from one rule to the next.

`\Q...\E` is always available: everything up to `\E` (or the end of the pattern) is literal, so `\Q1+1\E` matches the text `1+1`. A quoted string or `\Q...\E` block is one atom, so `"ab"+` matches `abab`.

Under `i`, a bracket list is folded before it is negated, so `(?i)[^a]` matches neither `a` nor `A`. POSIX classes inside brackets are folded too (`(?i)[[:upper:]]` matches lower case letters), but escapes such as `\p{Upper}`, `\d` and `\w` are left as they are.

### Array Format

A compiled lexer is a single flat `int[]`. States are stored back to back, and every reference to a state is a jump relative to the state it leaves from, so the array can be embedded as-is: no decoding step, no pointers, no fix-ups. The format is built to keep the numbers small: a typical ASCII keyword or route table built with `--no-error` fits in `int8_t`.

This is the format Luthor 7 and later write by default. The format of Luthor 6 and earlier is still available with `--legacy`; see [Legacy format](#legacy-format).

#### Header

| Index | Meaning |
|---|---|
| `dfa[0]` | The newline code unit in the table's encoding, used by `^` and `$` (10 for UTF-8/16/32; 37 for EBCDIC; `-1` if the encoding has none) |
| `dfa[1]` | The start state begins here |

#### State record

A state that starts at index `s` is a header element, then only the fields its flags say are there, then its ranges:

| Element | Present | Meaning |
|---|---|---|
| `h` | always | Header. If `h >= 0`, the state has `h >> 4` ranges (0 to 7). If `h < 0`, the range count is the next element. Either way, `h & 15` holds the flags below |
| `n` | `h < 0` | Number of ranges, for states with more than 7 |
| `accept` | flag 1 | Accept id (the rule's line number, starting at 0). Without flag 1 the state doesn't accept |
| `bol` | flag 2 | The state reached through a `^` anchor, as a jump: it starts at `s + bol` |
| `eol` | flag 4 | The state reached through a `$` anchor, as a jump: it starts at `s + eol` |
| ranges | always | `n` ranges, each `min, max, jump`: code units `min` through `max` (inclusive) go to the state at `s + jump` |

Flag 8 marks a state whose ranges may be compact: a range of a single code unit `c` can then be written as two elements, `-(c + 1), jump`, instead of `c, c, jump`. Code units are never negative, so a negative `min` always means a single unit. Luthor only sets flag 8 on states with at most 8 ranges, so a matcher that binary-searches states with many ranges can count on them having fixed 3-element ranges.

Jumps are relative to the start of the state they leave from, so a state that loops back to itself has a jump of 0, and a jump can be negative.

The ranges of a state are sorted by `min` and never overlap, so a matcher can stop scanning as soon as a range starts above the current code unit. When two rules match the same text, the lower accept id wins; that is decided when the table is built, so the matcher never has to.

#### Element width

`luthor` reports the smallest signed integer width that holds every element (`%WIDTH%` in [templates](#templates)). Code units decide it as much as jumps do: anything above 127 needs 16 bits. That includes the bytes 128–255 the error rule covers in UTF-8 and single-byte tables, so tables meant to fit in 8 bits are usually built with `--no-error` from ASCII rules. Values above 32767, such as UTF-16 code units of `0x8000` and up or UTF-32 codepoints past `U+7FFF`, need 32 bits.

#### Code units and encodings

The table works on code units, never on decoded characters. The input must be in the encoding the table was generated for:

| Encoding | One step of the matcher reads | Range of values |
|---|---|---|
| UTF-8 | one byte | 0–255 |
| UTF-16 | one `char` (a supplementary character is two steps: its surrogate pair) | 0–65535 |
| UTF-32 | one codepoint | 0–1114111 |
| Single-byte code pages (ASCII, ISO-8859-x, Windows-125x, EBCDIC) | one byte | 0–255 |

Multi-unit characters are handled by extra intermediate states inside the table, so the matcher never decodes anything. A UTF-8 table can be walked over raw bytes in C with no Unicode library.

#### Example walkthrough

`[A-Za-z_][A-Za-z0-9_]*` in UTF-8, without the error rule:

```
index  0: 10                                  newline is 10
index  1: 56,                                 state 1 (start): 56 = 3 << 4 | 8: 3 ranges, compact
          65, 90, 9,                            'A'-'Z' -> 1 + 9 = state 10
          -96, 9,                               '_' (-(95 + 1)) -> state 10
          97, 122, 9                            'a'-'z' -> state 10
index 10: 73, 0,                              state 10: 73 = 4 << 4 | 8 | 1: 4 ranges, compact, accepts id 0
          48, 57, 0,                            '0'-'9' -> state 10 (itself)
          65, 90, 0,                            'A'-'Z' -> state 10
          -96, 0,                               '_'     -> state 10
          97, 122, 0                            'a'-'z' -> state 10
```
![identifier graph](identifier.jpg)

All 23 elements fit in `int8_t`. Matching `foo_1 bar`: start at state 1; `f` moves to state 10 (accepting, so remember "id 0, length 1"); `o`, `o`, `_` and `1` stay in state 10, each time remembering the longer match; the space matches no range, so matching stops. The result is the last remembered match: id 0, length 5.

#### Anchors

`^` and `$` are zero-width, so they are not ranges. They are the `bol` and `eol` fields: extra edges that the matcher takes without consuming input. Here is `^#[a-z]*$`:

```
index  0: 10
index  1: 2, 2,                   start: flag 2, no ranges; only reachable through ^, so bol -> 1 + 2 = 3
index  3: 24, -36, 3,             1 range, compact: '#' -> 3 + 3 = 6
index  6: 20, 5, 97, 122, 0,      1 range, flag 4: at a line end, eol -> 6 + 5 = 11; 'a'-'z' -> 6
index 11: 17, 0, 97, 122, -5      1 range, accepts id 0; 'a'-'z' -> 11 - 5 = 6
```
![directive graph](directive.jpg)

Before each step the matcher:

1. takes `bol` if it is at the start of a line: the first unit of the input, or right after a newline;
2. then takes `eol` if the next unit is the newline (`dfa[0]`) or there is no more input;
3. then checks `accept`.

Taking an anchor edge keeps every other possibility alive. That is why state 11 still has the `a`-`z` range: a state reached through `$` can go on consuming input for rules that don't end there. A lexer has to tell the matcher whether each token starts at the beginning of a line. The examples below take this as `at_line_start`.

#### Lazy quantifiers

Lazy matching is resolved entirely when the table is built. There is nothing for the matcher to do. Compare `a.*b` and `a.*?b` (UTF-32, without the error rule):

```
a.*b    ... index 16:  73, 0,  0, 9, -12,  11, 97, -12,  -99, 0,  99, 1114111, -12
a.*?b   ... index 16:  1, 0
```

The tables are identical except for the accepting state. In the lazy table it has no ranges left, so the match ends at the first `b` instead of the last one.

#### Matching loop

Every traversal follows the same steps:

1. Start at `state = 1`, with `accept = -1`.
2. Read the state's header, and take the `bol` and `eol` edges as described above, reading the header of each state an edge leads to.
3. If the state accepts, remember its accept id and the current length.
4. Find the range containing the next code unit. If there is none, or the input is exhausted, stop.
5. Move to `state + jump` and repeat from step 2.

The result is the last remembered accept id and length. A length of 0 means nothing matched. Tables built with the error rule (below) never return that except at the end of input.

**C** (UTF-8 or single-byte tables; use `int8_t` or `int16_t` for `dfa` to match the table's width)

```c
#include <stddef.h>

/* Decodes the header of the state at offset s. Returns the offset of its first range. */
static int luthor_header(const int *dfa, int s, int *count, int *accept, int *bol, int *eol)
{
    int h = dfa[s], p = s + 1;
    *count = h >= 0 ? h >> 4 : dfa[p++];        /* h < 0: the range count follows */
    *accept = (h & 1) ? dfa[p++] : -1;
    *bol = (h & 2) ? s + dfa[p++] : -1;
    *eol = (h & 4) ? s + dfa[p++] : -1;
    return p;
}

/* Longest match at the start of s[0..n). Returns the accept id, or -1 if nothing matched.
   *len receives the match length in code units. at_line_start: 1 if s[0] begins a line. */
int luthor_match(const int *dfa, const unsigned char *s, size_t n, int at_line_start, size_t *len)
{
    int state = 1, accept = -1, bol = at_line_start;
    size_t i = 0;
    *len = 0;
    for (;;) {
        int count, acc, to_bol, to_eol, r = luthor_header(dfa, state, &count, &acc, &to_bol, &to_eol);
        if (bol && to_bol != -1)                                                      /* ^ */
            r = luthor_header(dfa, state = to_bol, &count, &acc, &to_bol, &to_eol);
        if ((i == n || s[i] == dfa[0]) && to_eol != -1)                               /* $ */
            r = luthor_header(dfa, state = to_eol, &count, &acc, &to_bol, &to_eol);
        if (acc != -1) { accept = acc; *len = i; }
        if (i == n) break;
        int c = s[i], next = -1;
        for (int k = 0; k < count; k++) {
            int lo = dfa[r++], hi;
            if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[r++];   /* a single code unit */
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
```

**C#** (UTF-16 tables)

```csharp
internal static class LuthorDfa
{
    // Decodes the header of the state at s. Returns the offset of its first range.
    static int Header(int[] dfa, int s, out int count, out int accept, out int bol, out int eol)
    {
        int h = dfa[s], p = s + 1;
        count = h >= 0 ? h >> 4 : dfa[p++];
        accept = (h & 1) != 0 ? dfa[p++] : -1;
        bol = (h & 2) != 0 ? s + dfa[p++] : -1;
        eol = (h & 4) != 0 ? s + dfa[p++] : -1;
        return p;
    }

    // Longest match at text[pos..]. Returns (accept id or -1, length in code units).
    // This version reads UTF-16 chars; for a UTF-8 table use ReadOnlySpan<byte> instead.
    internal static (int Accept, int Length) Match(int[] dfa, ReadOnlySpan<char> text, int pos = 0, bool atLineStart = true)
    {
        int state = 1, accept = -1, length = 0, i = pos;
        bool bol = atLineStart;
        while (true)
        {
            int r = Header(dfa, state, out int count, out int acc, out int toBol, out int toEol);
            if (bol && toBol != -1)                                                        // ^
                r = Header(dfa, state = toBol, out count, out acc, out toBol, out toEol);
            if ((i == text.Length || text[i] == dfa[0]) && toEol != -1)                    // $
                r = Header(dfa, state = toEol, out count, out acc, out toBol, out toEol);
            if (acc != -1) { accept = acc; length = i - pos; }
            if (i == text.Length) break;
            int c = text[i], next = -1;
            for (int k = 0; k < count; k++)
            {
                int lo = dfa[r++], hi;
                if (lo < 0) { lo = -lo - 1; hi = lo; } else hi = dfa[r++];             // a single code unit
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
}
```

**Python** (any table, given a sequence of code units)

```python
def luthor_header(dfa, s):
    """Decodes the header of the state at offset s:
    (range count, accept, bol, eol, offset of the first range)."""
    h, p = dfa[s], s + 1
    if h >= 0:
        count = h >> 4
    else:                                   # the range count follows
        count, p = dfa[p], p + 1
    accept = bol = eol = -1
    if h & 1:
        accept, p = dfa[p], p + 1
    if h & 2:
        bol, p = s + dfa[p], p + 1
    if h & 4:
        eol, p = s + dfa[p], p + 1
    return count, accept, bol, eol, p


def luthor_match(dfa, units, pos=0, at_line_start=True):
    """Longest match at units[pos:]. units is a sequence of ints (code units):
    bytes for UTF-8 tables, [ord(c) for c in s] for UTF-32 tables.
    Returns (accept id or -1, length)."""
    state, accept, length, i, bol = 1, -1, 0, pos, at_line_start
    while True:
        count, acc, to_bol, to_eol, r = luthor_header(dfa, state)
        if bol and to_bol != -1:                                                # ^
            state = to_bol
            count, acc, to_bol, to_eol, r = luthor_header(dfa, state)
        if (i == len(units) or units[i] == dfa[0]) and to_eol != -1:            # $
            state = to_eol
            count, acc, to_bol, to_eol, r = luthor_header(dfa, state)
        if acc != -1:
            accept, length = acc, i - pos
        if i == len(units):
            break
        c, nxt = units[i], -1
        for _ in range(count):
            lo, r = dfa[r], r + 1
            if lo < 0:                          # a single code unit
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
```

In Python, pass `text.encode("utf-8")` for a UTF-8 table (indexing `bytes` gives ints), or `[ord(c) for c in text]` for a UTF-32 table.

#### Legacy format

`luthor --legacy`, `luthor.py --legacy` and `Compiler.Compile(..., legacy: true)` write the format of Luthor 6 and earlier, for matchers written against it. Every state is `4 + 3n` ints, and every reference to a state is its absolute index in the array, with `-1` for "none":

| Offset | Field | Meaning |
|---|---|---|
| `+0` | `accept` | Accept id if the state accepts, else `-1` |
| `+1` | `bol` | Index of the state reached through a `^` anchor, or `-1` |
| `+2` | `eol` | Index of the state reached through a `$` anchor, or `-1` |
| `+3` | `n` | Number of transition ranges |
| `+4`… | `min, max, target` | `n` triples. Code units `min` through `max` (inclusive) go to the state at index `target` |

`dfa[0]` is the newline code unit, as above. A matcher for it reads `dfa[state]`, `dfa[state + 1]`, `dfa[state + 2]` and `dfa[state + 3]` directly and moves to `target` instead of `state + jump`.

#### The error rule

Tables are built with a catch-all rule at the lowest priority. It gets the accept id after the last rule, and it matches exactly one character wherever no other rule matches. Any code unit that can't start a valid character also becomes an error token of its own. That covers invalid UTF-8 bytes, lone surrogates in UTF-16, values above U+10FFFF in UTF-32, and bytes a code page doesn't define. A truncated multi-byte sequence becomes a single error token covering the units that were read.

With the error rule, every position in the input produces a token of length at least 1. On valid input, error tokens always cover whole characters (for example, both bytes of `é` in UTF-8). A lexer never has to decide how far to skip; it just advances by the match length and treats the error id like any other token:

```c
size_t pos = 0, len;
while (pos < n) {
    int at_line_start = pos == 0 || s[pos - 1] == dfa[0];
    int id = luthor_match(dfa, s + pos, n - pos, at_line_start, &len);
    /* token `id` is s[pos .. pos + len); id == number of rules means "error" */
    pos += len;
}
```

The error rule never changes what the other rules match. It only fills in the positions where they match nothing, and when it ties with another rule, the other rule wins. It makes tables somewhat larger (about a third, for the C-like lexer used in the examples), mostly because the start state gains ranges that cover every gap.

## Delazy

Delazy is a companion tool that takes a regular expression and replaces any lazy quantifiers with greedy ones. It is more of a curiousity than practical, but it may be useful for testing or for generating an expression that can be used with a standard DFA engine. There is no python port, and it's not shipped as a dotnet tool, but you can build it from the source in the `delazy` folder.