# Regex in BigFix Relevance

BigFix client relevance has **three regex inspector families**. They use different syntax,
exist on different client versions, and - for the oldest family - behave differently on each
OS. Pick the family before you write the pattern.

Everything marked **(verified 2026-12-07)** comes from real `qna` runs on macOS (arm64 and
x86_64), Linux (Debian 12) and Windows at qna 10.0.16.61 and 11.0.7.61, published in
[jgstew/bigfix-content `relevance/RegEx`](https://github.com/jgstew/bigfix-content/tree/main/relevance/RegEx).
The runnable `.qna` files are vendored under `examples/regex/`. Engine and availability facts
come from the
[BigFix regular expression reference](https://developer.bigfix.com/relevance/reference/regular-expression.html).

## 1. Pick the family

| Inspector | Clients | Engine | Cross-platform | Use it when |
| --- | --- | --- | --- | --- |
| `regex`, `case insensitive regex` | all (8.0+) | Windows: Boost; UNIX: **OS native** | **no** - differs by OS | The content must run on any client version, or you are maintaining existing `regex` content. Stick to the portable subset in section 3. |
| `posix regex` | 11.0.3+ | Boost 1.78 on every OS | yes (on the tested OSes) | Every target client is 11.0.3+ and POSIX ERE syntax is enough. |
| `perl regex`, `case insensitive perl regex` | Windows 10.0.8+, UNIX 11.0.0+ | Boost (1.36 on Windows 10.x, 1.78 on 11.x) | yes, apart from non-ASCII `.` | You need lookaround, lazy quantifiers, `(?:...)`, backreferences or inline flags. |

**`posix regex` is not an alias of `regex`.** On UNIX, plain `regex` deliberately keeps the
OS-native library for backward compatibility with 10.x, even on 11.0.3+. Only on Windows do
`regex` and `posix regex` share an engine.

Not available at any version: Solaris SPARC and Tiny Core Linux have neither `posix regex` nor
`perl regex`. On Solaris they exist on x86/x64 only. AIX gets `perl regex` from 11.0.3.

### Default choice

If you do not know every target client's version, use plain `regex` and the portable subset.
A pattern written in the portable subset is also correct under the other two families, so it
is the safe thing to put in shared content.

## 2. The rule that bites hardest: an undefined operator is not trappable

On a client that lacks the inspector, `posix regex` / `perl regex` is an **undefined
operator**. That fails at bind time, which kills the whole expression, and `| fallback`
error trapping does **not** catch it **(verified 2026-12-07)**:

```text
(exists matches (perl regex "a") of "a") | false
// Linux 10.0.16: The operator "perl regex" is not defined.
```

An `if ... then ... else` version check **does** protect it, because the branch that is not
taken is never bound:

```text
if (version of client >= "11.0") then (exists matches (perl regex "a") of "a") else false
// Linux 10.0.16: False    Linux 11.0.7: True
```

For a mixed fleet, put the portable plain-`regex` pattern in the `else` branch:

```text
(if (version of client >= "11.0" or (windows of operating system and version of client >= "10.0.8"))
 then (exists matches (perl regex "\b\d{3}-\d{2}-\d{4}\b") of it)
 else (exists matches (regex "(^|[^[:alnum:]_])[0-9]{3}-[0-9]{2}-[0-9]{4}([^[:alnum:]_]|$)") of it)
) of "ssn 123-45-6789 x"
// True on Linux 10.0.16 and 11.0.7, Windows 10.0.16 and 11.0.7, macOS 10.0.16
```

Use `version of client >= "11.0.3"` to guard `posix regex`.

## 3. Plain `regex`: the portable subset

The old inspectors run a different engine on each UNIX OS, so a pattern can be **silently
false** on one platform - no error, just a wrong answer. That is the dangerous outcome,
because the relevance looks fine.

### Portability matrix (verified 2026-12-07)

| Feature | Example | macOS | Linux | Windows | Portable? |
| --- | --- | --- | --- | --- | --- |
| Literals, `.`, `*`, `+`, `?` | `ab+c` | yes | yes | yes | **yes** |
| Alternation, capturing groups | `(cat\|dog)s?` | yes | yes | yes | **yes** |
| Anchors | `^abc$` | yes | yes | yes | **yes** |
| Intervals | `x{2,3}`, `[0-9]{4}` | yes | yes | yes | **yes** |
| Bracket expressions | `[A-Za-z0-9_-]`, `[^.]` | yes | yes | yes | **yes** |
| POSIX classes | `[[:digit:]]`, `[[:space:]]`, `[[:alnum:]]`, `[[:upper:]]` | yes | yes | yes | **yes** |
| Backslash-escaped metachar | `a\+b`, `a\.b` | yes | yes | yes | yes (but prefer `[+]`, `[.]`) |
| `\d` | `\d` | **silently false** | **silently false** | yes | **no** - use `[0-9]` |
| `\s` | `a\sb` | **silently false** | yes | yes | **no** - use `[[:space:]]` |
| `\w` | `\w+` | **silently false** | yes | yes | **no** - use `[[:alnum:]_]` |
| `\b` word boundary | `\bcat\b` | **silently false** | yes | yes | **no** - see section 4 |
| BSD word boundary | `[[:<:]]cat[[:>:]]` | yes | **error** | yes | **no** |
| Backreference | `^(a)\1$` | **wrong (false)** | yes | **error** | **no** |
| Lazy quantifier | `a.*?b` | **error** | yes | **error** | **no** - use a negated class |
| Non-capturing group | `(?:ab)+` | error | error | error | **no** - use `(ab)+` |
| Inline flags | `(?i)abc` | error | error | error | **no** - use `case insensitive regex` |
| Lookahead / lookbehind | `a(?=b)` | error | error | error | **no** |
| Empty alternative | `x(a\|)y` | **error** | yes | 11.0.7 yes, 10.0.16 **error** | **no** - use `x(a)?y` |
| Leftmost-longest | see below | native (`E\|F`) | native (`E\|F`) | Boost (`DE\|F`) | **no** |
| Non-ASCII subject | `"é abc"` | **error on one host** | yes | yes | mostly - see section 6 |

"Silently false" means no error at all: the match just fails, the relevance looks fine, and the
answer is wrong.

Leftmost-longest, using the reference's own example:

```text
concatenation "|" of parenthesized parts of first match (regex "^D?(.+)(F)") of "DEFG"
// macOS, Linux (native): E|F      Windows (Boost): DE|F
// posix regex, every OS:  DE|F
```

### The nine rules

1. **No backslash shorthands.** Never `\d`, `\s`, `\w`, `\b`. Use `[0-9]`, `[[:space:]]`,
   `[[:alnum:]_]` and the boundary pattern in section 4.
2. **No Perl syntax.** No `(?:...)`, `(?i)`, `(?=...)`, `(?!...)`, `(?<=...)`, lazy
   quantifiers (`*?`, `+?`, `??`) or backreferences (`\1`). If you need them, use `perl regex`
   behind a version guard.
3. **Plain capturing groups for grouping.** `(ab)+`, not `(?:ab)+`.
4. **A negated class instead of a lazy match.** Write `"[^"]*"`, not `".*?"`.
5. **Optional parts with `?`, not an empty alternative.** `x(a)?y`, not `x(a|)y`.
6. **Bracket literals over backslash escapes.** `[.]`, `[+]`, `[*]`, `[$]`, `[?]` read better
   inside relevance strings and are unambiguous everywhere.
7. **Case-insensitivity from the inspector**, not the pattern: `case insensitive regex "..."`.
8. **Never depend on which alternative or group length wins.** The native engines and Boost
   disagree on leftmost-longest. Anchor or tighten the pattern so only one match is possible.
9. **Escape relevance-string characters.** `"` is `%22`, a literal `%` is `%25`. Relevance
   strings have **no backslash escapes**, so `\` passes straight through to the regex engine -
   write `\d` as `\d`, not `\\d`.

## 4. Word boundaries without `\b`

No `regex` boundary syntax works on all three OSes. Match the neighbouring character (or the
start/end of the string) explicitly:

```text
(^|[^[:alnum:]_])WORD([^[:alnum:]_]|$)
```

Verified to match `a cat sat` and `cat`, and to reject `concat`, on all three OSes. It
**consumes** the neighbouring character, so use it to test for or count occurrences, not to
extract the bare word. For extraction, capture the word and take part 2:

```text
parenthesized part 2 of first match (regex "(^|[^[:alnum:]_])(cat)([^[:alnum:]_]|$)") of "a cat sat"   // "cat"
```

## 5. Counting: `matches` overlaps, on every family

**`matches` returns one match per starting position**, including overlapping matches and
suffixes of earlier matches. This is true for `regex`, `posix regex` and `perl regex` alike
**(verified 2026-12-07)**:

```text
matches (regex "[0-9]+") of "1 22 333"        // 1, 22, 2, 333, 33, 3   -> 6, not 3
number of matches (regex "aa") of "aaaa"      // 3, not 2
(start of it) of matches (regex "[0-9]+") of "1 22 333"   // 0, 2, 3, 5, 6, 7 - the overlap, directly
```

`\b` and lookbehind do **not** fix it. `\b[0-9]+` and `(?<![0-9])[0-9]+` still return 6, because
each search restarts on the remainder of the string and the assertion cannot see the digit
behind it. Only a boundary that **consumes** the preceding character gives true counts:

```text
number of matches (regex "(^|[^0-9])[0-9]+") of "1 22 333"         // 3
number of matches (posix regex "(^|[^0-9])[0-9]+") of "1 22 333"   // 3
number of matches (perl regex "(^|[^0-9])[0-9]+") of "1 22 333"    // 3
```

**`first matches` is not that fix, but it is usually the one an audit wants.** It returns at
most one match **per subject string** (per pattern, for the plural `regexes` forms), so it
counts the strings - the lines, the prompts - that match:

```text
number of first matches (regex "[0-9]+") of "1 22 333"          // 1
number of first matches (regex "[0-9]+") of ("1 22"; "333")     // 2
number of first matches (regexes ("a"; "b")) of "aabb"          // 2: one per pattern
```

A plural subject sums: `number of matches (...) of <strings>` is the total over all of them.

## 6. Non-ASCII text

**macOS, plain `regex`:** on one macOS client (arm64, qna 10.0.16), **any** `regex` against a
subject containing a non-ASCII character - an em dash, emoji or accented letter - failed with
`Regex Error - Empty expression`, whatever the pattern. A macOS x86_64 client on both 10.0.16
and 11.0.7 handled the same input correctly; the cause was not identified. Treat it as possible
on any macOS endpoint:

```text
exists matches (regex "emoji") of "dash — emoji"   // that host: error; elsewhere: True
```

Consequence: when scanning real-world text (logs, JSON, user documents), the scan either errors
or - inside `whose` - silently skips every line with non-ASCII text. Pre-filter with `contains`
/ `starts with`, which still work, and save regex for what they cannot express. `posix regex`
and `perl regex` handled non-ASCII subjects on every tested OS.

**`.` is a byte on Linux and Windows:**

```text
number of matches (posix regex "^.$") of "é"   // macOS: 1; Linux, Windows: 0
number of matches (perl regex "^.$") of "é"    // macOS 11.0.7: 1; Linux, Windows: 0
```

Never use `.` or `{n}` to count non-ASCII characters, and do not rely on Unicode properties -
`\p{L}` is false (not an error) under `perl regex` on every tested platform, and `(*UTF8)` is
an error.

## 7. `posix regex` specifics (11.0.3+)

Identical results on macOS, Linux and Windows 11.0.7 **(verified 2026-12-07)**:

| Feature | Example | Result |
| --- | --- | --- |
| Literals, `.`, `*`, `+`, `?`, alternation, groups, anchors, intervals | `^x{2,3}$` | yes |
| Bracket expressions, POSIX classes | `[^.]`, `[[:digit:]]` | yes |
| Shorthands | `\d`, `\s`, `\w` | **yes** (unlike plain `regex` on macOS) |
| Word boundary | `\bcat\b` rejects `concat` | **yes** |
| BSD word boundary | `[[:<:]]cat[[:>:]]` | yes |
| Empty alternative | `x(a\|)y` | yes |
| Non-ASCII subject | `"é abc"` | yes |
| Backreference | `^(a)\1$` | **error** |
| Non-capturing group | `(?:ab)+` | **error** |
| Inline flags | `(?i)abc` | **error** |
| Lookahead / lookbehind | `a(?=b)` | **error** |
| Lazy quantifier | `a.*?b` | **error** |

Inspector forms that work: `posix regex`, `posix regular expression`, the plural
`posix regexes` / `posix regular expressions`, and `posix regex escape of "a.b*c"` -> `a\.b\*c`.

**There is no working case-insensitive `posix regex`.** `case insensitive posix regex` is
documented from 11.0.3 but was **not defined** on any tested 11.0.7 client, and `(?i)` is an
error. Lowercase the subject instead:

```text
exists matches (posix regex "abc") of ("xABCx" as lowercase)   // True
```

That is also the general lesson: do not assume a documented inspector exists. Test it.

## 8. `perl regex` specifics

Verified on macOS, Linux and Windows 11.0.7 with identical results; the last column is Windows
10.0.16 (Boost 1.36) **(verified 2026-12-07)**:

| Feature | Example | 11.0.7 (all OSes) | Windows 10.0.16 |
| --- | --- | --- | --- |
| Shorthands | `\d`, `\s`, `\w` | yes | yes |
| Word boundary | `\bcat\b` | yes | yes |
| Non-capturing group | `^(?:ab)+$` | yes | yes |
| Inline flags | `(?i)abc`, `(?x) a b c` | yes | yes |
| Lookahead / lookbehind | `a(?=b)`, `(?<![0-9])[0-9]+` | yes | yes |
| Lazy quantifier | `%22(.*?)%22` on `"a" "b"` gives `a` | yes | yes |
| Backreference | `^(a)\1$` | yes | yes |
| Atomic group | `(?>a+)b` | yes | yes |
| String anchors | `\Aabc\z` | yes | yes |
| POSIX classes | `[[:digit:]]` | yes | yes |
| Named group | `(?<n>b+)` | yes | **error** |
| Possessive quantifier | `a++b` | yes | **error** |
| Unicode properties | `\p{L}` | **no (false)** | no |
| `(*UTF8)` verb | `(*UTF8)^.$` | **error** | error |

For portability across perl engine versions, **avoid named groups and possessive quantifiers**.
Use numbered groups with `parenthesized part N`, and atomic groups `(?>...)`.

Lookbehind does work for **extraction** with `first match`, even though it does not fix
counting:

```text
parenthesized part 1 of first match (perl regex "(?<![0-9])([0-9]{3})(?![0-9])") of "1234 567"   // "567"
```

Escape literal text taken from data with `perl regex escape` (or `posix regex escape`):

```text
exists matches (perl regex (perl regex escape of "a.b")) of "xa.bx"   // True
perl regex escape of "a.b*c"                                          // a\.b\*c
```

## 9. Matching text stored inside JSON

When the lines you scan are JSON (`.jsonl` logs, transcripts, API dumps), the text inside a
JSON string carries **literal escape sequences**. A newline is the two characters `\n`, a tab
is `\t`, a quote is `\"`. To the regex engine `\n` followed by a word is just more word
characters, so `\b` sees no boundary:

```text
"config\npassword=Sup3rS3cret"   // stored as: config \ n password=...
                                 // "npassword" is one word to \b
```

Use a left boundary that also accepts a preceding JSON escape (`perl regex`, since it needs
lookbehind):

```text
(?:(?<![A-Za-z0-9_])|(?<=\\[nrt]))WORD(?![A-Za-z0-9_])
```

`\\` in the pattern is one literal backslash; relevance passes it through unchanged. Allow an
optional `\\%22` (an escaped `\"`) wherever a quote can appear. Verified on macOS, Linux and
Windows 11.0.7:

```text
number of first matches (perl regex "\bpassword\s*[:=]") of "config\npassword=Sup3rS3cret"                                    // 0: missed
number of first matches (perl regex "(?:(?<![A-Za-z0-9_])|(?<=\\[nrt]))password\s*[:=]") of "config\npassword=Sup3rS3cret"     // 1
number of first matches (perl regex "(?:(?<![A-Za-z0-9_])|(?<=\\[nrt]))password\s*[:=]") of "mypassword=Sup3rS3cret"           // 0: still a boundary
number of first matches (perl regex "password\s*[:=]") of "{\%22password\%22: \%22hunter22\%22}"                               // 0: the \" is in the way
number of first matches (perl regex "(?:(?<![A-Za-z0-9_])|(?<=\\[nrt]))password(?:\\%22)?\s*[:=]\s*(?:\\%22)?[^\s\\]{6,}") of "{\%22password\%22: \%22hunter22\%22}"   // 1
```

JSON also manufactures false positives:

- **UUIDs look like card numbers.** A fragment such as `12345678-2222-3333` matches a loose
  16-digit pattern, and JSON logs are full of UUIDs. Reject matches next to `-<hex>` with
  `(?<![0-9A-Fa-f]-)` ... `(?![A-Za-z0-9_]|-[0-9A-Fa-f])`, and require consistent separators
  with a backreference: `\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}`.
- **Value patterns must stop at a backslash.** Use `[^\s\\]`, not `\S`, so a value does not run
  on into the next `\n` or `\"`.

## 10. Error behaviour

- **A regex error fails the whole expression**, including every other part of a tuple or `;`
  list. Test each new pattern on its own first.
- **Inside `whose (...)` an error silently drops the item.** `lines whose (exists matches
  (regex "...") of it)` skips the lines that error, so the count is too low and nothing says
  so. A plural `number of matches (regex ...) of <strings>` surfaces the error instead.
- **To trap a pattern error and keep the rest of the output**, wrap the cast result:
  `((exists matches (regex "...") of "x") as string | "ERR")`.
- **An undefined operator is not trappable** - see section 2. Only an untaken `if` branch
  avoids it.

## 11. Worked example: a 16-digit card-shaped token

Portable, works on every client and OS:

```text
exists matches (case insensitive regex "(^|[^[:alnum:]_])[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}([^[:alnum:]_]|$)") of it
```

The common non-portable version, **silently false on macOS**:

```text
exists matches (regex "\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b") of it
```

Where every client is new enough:

```text
exists matches (posix regex "\b[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}\b") of it   // 11.0.3+
exists matches (perl regex "\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b") of it                // Windows 10.0.8+, UNIX 11.0.0+
// "x 4111 1111 1111 1111 y": True      "x 41111111111111112 y": False   (macOS, Linux, Windows 11.0.7)
```

## 12. Testing a pattern

Syntax and lint first:

```bash
uvx bigfix-relevance-analyzer --dialect client "<expression>"
```

Then evaluate on each target OS with
[bigfix-remote-client-relevance](https://github.com/jgstew/bigfix-remote-client-relevance)
(no BES client install needed):

```bash
bigfix-remote-client-relevance --container debian:12 --qna-version 11.0.7.61 '<expression>'
bigfix-remote-client-relevance <windows-host> --user <user> '<expression>'
bigfix-remote-client-relevance <mac-host> --user <user> --become --qna-version 11.0.7.61 '<expression>'
```

`bf-root-server qna-eval-client-relevance` works too where a lab target is available.

**Pin `--qna-version` and confirm it with `version of client`.** A host's default qna may be
older than you assume - one macOS host answered 10.0.16 when 11.0.7 was expected, and then
every `posix regex` fails as undefined. To prove a version guard works, run the same expression
against `--qna-version 10.0.16.61` as well.

For each pattern test three subjects: one that **should match**, one that **should not match**,
and one with **non-ASCII text**. A pattern that comes back False on every input is suspect -
it is probably using a feature the engine silently ignores (`\d`, `\s`, `\w`, `\b`).

A probe that exercises several features in one expression, each trapped so one error does not
hide the rest:

```text
("wordb=" & ((exists matches (regex "\bcat\b") of "a cat sat") as string | "ERR")) & " ;; " &
("digit=" & ((exists matches (regex "\d") of "abc 5") as string | "ERR")) & " ;; " &
("portable=" & ((exists matches (regex "(^|[^[:alnum:]_])cat([^[:alnum:]_]|$)") of "a cat sat") as string | "ERR"))
```

## 13. Runnable examples

`examples/regex/` holds the upstream Fixlet Debugger files, one folder per family. Each `Q:`
starts with a relevance comment saying what it shows; `A:` is the real qna 11.0.7.61 answer and
`E:` is the error qna returned. `examples.qna` holds the cases that answer the same on all
three OSes; the `examples_macos.qna` / `examples_linux.qna` / `examples_windows.qna` files hold
the cases that differ, with each OS's actual answer.

| Path | Contents |
| --- | --- |
| `examples/regex/POSIX_BigFix_old-regex/` | plain `regex`: the portable subset, plus 10 OS-divergent cases |
| `examples/regex/POSIX_BigFix_new-posix-regex/` | `posix regex`, plus 2 divergent cases |
| `examples/regex/PERL_BigFix_new-perl-regex/` | `perl regex`, plus 1 divergent case |

If an answer changes on a newer client, update both the example and this file.

## Source

Adapted from [jgstew/bigfix-content `relevance/RegEx`](https://github.com/jgstew/bigfix-content/tree/main/relevance/RegEx)
(its README.md and the three per-family AGENTS.md files), with the `.qna` examples vendored
unchanged. The test matrix there was produced on 2026-12-07 against qna 10.0.16.61 and
11.0.7.61 on macOS arm64 and x86_64, Debian 12 and Windows. None of those runs were reproduced
while writing this file - treat the matrix as upstream-verified, and re-test anything you are
about to depend on.
