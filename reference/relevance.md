# BigFix Relevance Language Reference

Relevance is a typed, functional expression language. Every expression returns zero, one, or
many values of one type. There are no variables, loops, or side effects. Most bugs come from
three things: singular expressions that find nothing, operator precedence surprises, and type
mismatches. This document covers the language itself; see `inspectors.md` for what you can
inspect and `actionscript.md` for how relevance is substituted into actions.

Facts marked **(verified)** were evaluated on the developer.bigfix.com relevance evaluator
on 2026-11-04. Treat anything else as reliable-but-check when it matters.

## 1. Reading an expression

`property of property of object` reads left to right as "the X of the Y of the Z" and is
evaluated right to left: the object is produced first, then each property is applied.

```text
names of files of folder "C:\Windows"
^^^^^    ^^^^^    ^^^^^^^^^^^^^^^^^^^
3        2        1
```

Everything between keywords is either an inspector name (a phrase, possibly with spaces),
a literal, an operator, or parentheses. Inspector names and keywords are case-insensitive by
convention written in lower case. String literals use double quotes.

## 2. Singular vs plural (the most important rule)

| Form | Example | Returns 0 results | Returns 2+ results |
| --- | --- | --- | --- |
| singular | `name of file "C:\x.txt"` | **error**: "Singular expression refers to nonexistent object" | **error**: "refers to non-unique object" |
| plural | `names of files "C:\x.txt"` | nothing (no error) | all of them |

Rules of thumb:

- **Default to plural** inspector names (`files`, `keys`, `values`, `services`, `processes`).
  A Fixlet whose relevance errors is simply not relevant, and you will not know why.
  An Analysis property that errors shows `<error>` to operators.
- Use `exists` / `not exists` to turn a plural into a boolean: `exists files "x" of folder "y"`.
- Use `number of`, `maximum of`, `minimum of`, `sum of`, `concatenation`, or
  `unique values of` to collapse a plural into a singular when one value is required.
- Inside a `whose (...)` filter, a singular that fails for *one* item errors the *whole*
  expression. Write `exists values "DisplayName" whose (it as string = "x") of it`,
  not `value "DisplayName" of it as string = "x"`.
- `|` (error fallback) requires a **singular** left operand **(verified)**; see section 7.

## 3. Literals and types

| Type | Literal / constructor | Notes |
| --- | --- | --- |
| string | `"text"` | `%22` for a quote, `%0a` newline, `%0d` CR, `%09` tab, `%25` percent, `%7b` `%7d` braces (inside ActionScript substitution) |
| integer | `42`, `integer "42"` | 64-bit signed; `/` truncates **(verified: `7 / 2` = 3)**; `mod` for remainder |
| floating point | `"3.5" as floating point` | **No float literal exists: `3.5` is a parse error (verified).** Build from a string. |
| boolean | `true`, `false` | lower case |
| version | `version "1.2.3"`, `"1.2.3" as version` | See section 8 for comparison semantics |
| time | `now`, `time "Wed, 04 Nov 2026 10:00:00 +0000"`, `"..." as time` | RFC 2822 style; `as string` reproduces it |
| date | `current date`, `date "04 Nov 2026"` | `year of`, `month of`, `day_of_month of`, `day_of_week of` |
| time interval | `3 * day`, `90 * minute`, `second`, `hour`, `week` | `time - time` gives an interval; `interval / hour` gives an integer |
| time of day | `current time of day`, `time of day "14:30:00"` | |
| regex | `regex "pattern"`, `posix regex "..."` (11.0.3+), `perl regex "..."` | Three families, three engines - see `regex.md`. Plain `regex` is **POSIX ERE, OS-native on UNIX**: `(?i)` is an error, so use `case insensitive regex`. `%22` for a quote inside the pattern; `\` passes through unescaped |
| tuple | `(a, b, c)` | `item 0 of`, `item 1 of` ... ; heterogeneous types allowed |
| set | `set of (plural)` | `elements of`, `size of`, `-` for difference, `contains`; union is just `set of (a ; b)` **(verified)** |

Common casts (`x as T`): `as string`, `as integer`, `as floating point`, `as version`,
`as boolean`, `as time`, `as date`, `as lowercase`, `as uppercase`, `as trimmed string`,
`as hexadecimal`. Casting a registry value: `value "Foo" of key "..." of registry as string`
(or `as integer` for DWORD values).

## 4. Operators and precedence (verified where marked)

From **tightest** to **loosest** binding. When in doubt, add parentheses: they are free.

1. Parentheses `( )`.
2. Property application `of` and filtering `whose ( )`.
3. Casts `as T`. They bind tighter than arithmetic, `&`, and comparisons, but looser than `of`:
   - `"abc" as uppercase & "d"` = `"ABCd"` **(verified)**
   - `2 + 3 as string` is a type error: it means `2 + ("3")` **(verified)**; write `(2 + 3) as string`
   - `name of it as lowercase` means `(name of it) as lowercase` (common idiom)
4. Multiplicative `*`, `/`, `mod`; then additive `+`, `-`.
5. String concatenation `&`: `"a" & "b" = "ab"` is `("a" & "b") = "ab"` → true **(verified)**.
6. Error fallback `|`. It binds tighter than comparisons: `1 = 1 | false` is a type error
   because it parses as `1 = (1 | false)` **(verified)**. Always parenthesize the left side:
   `(value "x" of key "..." of registry as string) | "missing"`.
7. Comparisons `=`, `!=`, `<`, `<=`, `>`, `>=`, `contains`, `does not contain`,
   `starts with`, `does not start with`, `ends with`, `does not end with`,
   `is contained by`, `is not contained by`.
8. Unary `not`, `exists`, `not exists`. These bind tighter than `and`/`or` **(verified:
   `not true and false` = false, `exists 1 and false` = false)** and `not` binds tighter
   than `=` **(verified: `not 1 = 2` is a type error)**. Write `not (a = b)`.
9. `and` binds tighter than `or` **(verified: `true or true and false` = true)**. Still write
   `(a and b) or c`: the reader should not have to know.
10. Tuple construction `,` binds tighter than `;` **(verified: `1; 2, 3` is a type error)**.
11. Plural union `;` concatenates result lists of the same type, preserving order and duplicates.
12. `if ... then ... else ...` is loosest: `if true then "x" else "y" & "z"` returns `"x"` and
    the `& "z"` belongs to the else branch **(verified)**. Parenthesize the whole conditional
    when you append to it.

## 5. `whose`, `it`, and tuples

```text
files whose (name of it ends with ".log" and size of it > 10 * 1024 * 1024) of folder "C:\Logs"
```

### Where `whose` binds

`whose` filters the expression **immediately to its left**, and `of` reaches to the right as far as
it can. So `A of B whose (f)` parses as `A of (B whose (f))`: the filter is applied to `B`, and `A`
is taken from whatever survives. It is never applied to the results of `A`.

```text
// WRONG: the filter runs against the paths, not against the array elements
exists (elements of (paths "$.mitigations" of json of "<J>") whose (exists (paths "$.state" of it) whose (it as string = "active")))

// RIGHT (preferred): whose directly after the thing being filtered
exists (elements whose (exists (paths "$.state" of it) whose (it as string = "active")) of (paths "$.mitigations" of json of "<J>"))

// RIGHT (alternative): parentheses make the filtered object the whole (A of B)
exists ((elements of (paths "$.mitigations" of json of "<J>")) whose (exists (paths "$.state" of it) whose (it as string = "active")))
```

Verified on a client (2026-12-10, literal JSON `{"mitigations":[{"mitigationId":"svc-disable-spooler","state":"active"}]}`):
the preferred and the grouped form return `True` for state `active` and `False` for `rolled_back`;
the wrong form returns `False` for both, with no error, so a Fixlet using it is simply never
relevant. Inside the filter, `it` is one array element.

Use the same shape whenever the inspector you want to filter sits at the start of a longer `of`
chain: `files whose (...) of folders ...`, not `files of folders ... whose (...)` (the latter
filters the folders). `validate_bes.py` warns on `elements of ... whose`.

- `it` is the current item of the nearest enclosing `whose` or `( ... ) of` context.
- Nested `whose` clauses shadow `it`. If you need the outer item inside the inner filter,
  restructure with a tuple or a second pass: `(name of it, exists files "a" of it) of folders ...`.
- `(expr) of plural` evaluates `expr` once per item with `it` bound: `(it * 2) of (1;2;3)`.
- Tuples of plurals form a **cross product**: `(names of files of folder "a", names of files of folder "b")`
  pairs every file with every file. Use `whose` or `item N of` deliberately.
- `(name of it, size of it) of files of folder "x"` is the standard way to report several
  properties per item. In an Analysis each tuple becomes one result row.

## 6. Conditionals

```text
if exists values "Foo" of keys "HKLM\SOFTWARE\Bar" of native registry
then (values "Foo" of keys "HKLM\SOFTWARE\Bar" of native registry as string)
else "not set"
```

- Condition must be a **singular boolean**. `if exists ...` is the safe form.
- Both branches must have the same type (cast with `as string` if needed).
- `if` is an expression, so it can appear inside `whose` clauses and tuples.
- Plural branches are allowed; the result is plural.

## 7. Error handling patterns

| Situation | Pattern |
| --- | --- |
| Value might not exist | `if exists X then X as string else "n/a"` |
| Expression might **error** (not just be empty) | `(singular expr) \| "fallback"` - left side must be singular **(verified)**; parenthesize it |
| Cast might fail (`"abc" as integer`) | `(integer "abc") | 0` **(verified)** or `exists match (regex "^[0-9]+$") of s` first |
| Filter item might lack a property | use `exists values "Name" whose (...) of it` inside `whose` |
| Need exactly one of many | `unique values of (...)` then `(it as string) of ...`, or `maximum of` / `minimum of` |
| Want "first" of a plural | there is no generic "first"; use `minimum of`, `maximum of`, `item 0 of (tuple)`, or filter harder |

`|` catches evaluation **errors** only. An empty plural is not an error, so `(names of files "x") | "none"`
does not help; use `if exists` instead.

Common error messages and what they mean:

| Message | Cause | Fix |
| --- | --- | --- |
| Singular expression refers to nonexistent object | singular inspector found nothing | plural form + `exists`, or `if exists` |
| Singular expression refers to non-unique object | singular inspector found 2+ | plural form, `unique values of`, `whose` filter |
| The operator "X" is not defined | wrong types around an operator or missing cast; often a precedence surprise | add parentheses and explicit casts |
| Incompatible types | `;` or `if` branches with different types; `\|` fallback of a different type | cast both sides to the same type |
| A singular expression is required | `|`, `if`, or a substitution got a plural | collapse with `concatenation`, `exists`, `number of` |
| "It" used outside of "whose" clause | `it` with no binding context | wrap in `(expr) of plural` or a `whose` |
| This expression contained a character which is not allowed | float literal, smart quotes, stray Unicode | `"3.5" as floating point`; plain ASCII quotes |
| The property X is not defined | wrong inspector name or wrong context (client vs session) | check `inspectors.md`, use the `search_inspectors` MCP tool |

## 8. Versions **(verified)**

Comparison uses only as many components as the **shorter** version has:

| Expression | Result |
| --- | --- |
| `"1.2.3" as version > "1.2" as version` | **false** |
| `"1.2.3" as version = "1.2" as version` | **true** |
| `"1.2.0" as version = "1.2" as version` | true |
| `"1.10" as version > "1.9" as version` | true (numeric components, not lexical) |
| `"10.0.19045" as version < "10.0.22621" as version` | true |

Consequences: `>=` is almost always what you want for "at least version X"; when checking
equality or "newer than", give both sides the same number of components (append `.0` to the
shorter literal). Casting a string with letters (`"1.2.3-beta"`) stops at the first non-numeric part.

## 9. Strings **(core inspectors verified)**

```text
length of s                          first 2 of "abcdef"  -> "ab"      last 3 of s
substring (0, 3) of "abcdef" -> "abc"   (start, length)
preceding text of first "." of "a.b.c"  -> "a"
following text of last "." of "a.b.c"   -> "c"
substrings separated by "," of "a,b,c"  -> plural "a" "b" "c"
tuple string items of "a, b, c"         -> plural trimmed items; tuple string item 1 of ...
concatenation ", " of ("a";"b";"c")     -> "a, b, c"
concatenation "%0a" of ((it as string) of (1;2))   -> multi-line string
s as lowercase | as uppercase | as trimmed string
s contains "x" | starts with | ends with
matches (regex "a(b+)c") of "xabbbcx"             -> plural match objects (one per start position)
parenthesized part 1 of first match (regex "a(b+)c") of "xabbbcx"  -> "bbb"
exists match (regex "^[0-9]+$") of "12345"
number of first matches (regex "[0-9]+") of <lines>  -> count of LINES that match, not occurrences
unique values of (plural strings)      -> distinct values; (multiplicity of it, it as string) of unique values of ...
lines of file "x"   lines containing "needle" of file "x"   line 1 of file "x"
```

Quoting inside relevance strings: use `%22` for a literal double quote. Backslashes are
literal (no escaping needed in paths): `"C:\Program Files\App"`.

Regex portability: plain `regex` runs the **OS-native engine on UNIX** and Boost on Windows, so
a pattern can be *silently false* on one platform with no error. `\d` matched nothing on Linux
**(verified: `exists match (regex "^\d+$") of "12345"` = false)** or macOS, and `\s`, `\w`, `\b`
are silently false on macOS. Prefer POSIX classes (`[0-9]`, `[[:space:]]`, `[[:alnum:]_]`) over
`\d`, `\s`, `\w`, and the consuming boundary `(^|[^[:alnum:]_])WORD([^[:alnum:]_]|$)` over `\b`.

Two more things that catch people on every family: `matches` returns one match **per starting
position**, so `number of matches (regex "[0-9]+") of "1 22 333"` is 6, not 3; and `posix regex`
(11.0.3+) or `perl regex` on a client that lacks it is an *undefined operator*, which `| fallback`
cannot trap - guard it with `if (version of client >= "11.0.3") then ... else ...`.

Full detail, including the per-OS feature matrix and the `perl regex` / `posix regex` families,
is in `regex.md`.

## 10. Numbers, time, sets

- Integer math only unless you cast to `floating point`; `/` truncates.
- Size units: `size of file / (1024 * 1024)` for MB. `size of ram` is bytes.
- `now - boot time of operating system` is a time interval; `/ hour` makes it an integer.
- `(now - modification time of file "x") > 7 * day`.
- `current date - date "01 Jan 2024"` is an interval of days.
- Sets **(verified)**: `size of (set of (1;2;2;3))` = 3; `elements of (set of (1;2) - set of (2))` = 1;
  `set of X contains 2`. Sets are the cheap way to de-duplicate or diff two plural lists.

## 11. Performance

- Filter early: `files whose (...) of folder` beats collecting everything then filtering.
- Avoid `descendants of folder` on large trees and `files of folders of folders of ...` fan-outs.
- Prefer registry or `wmi` over spawning file enumerations; prefer `version of file` over
  reading content.
- WMI (`selects "..." of wmi`) is slow and sometimes unavailable; guard with `if exists wmi`.
- In Analyses, set `EvaluationPeriod` to how fast the value changes (P1D for hardware).
- A Fixlet's relevance list is evaluated top to bottom with short-circuit AND: put the cheap
  platform check (`windows of operating system`) first.

## 12. Client vs session relevance

| | Client relevance | Session relevance |
| --- | --- | --- |
| Runs on | each endpoint's agent | the console / Web Reports / REST API (`/api/query`) |
| Inspects | that computer | the server database: `bes computers`, `bes fixlets`, `bes actions`, `bes properties`, `bes sites` |
| Used in | Fixlet/Task/Analysis/Baseline relevance, ActionScript `{ }` substitution, computer groups | dashboards, reports, REST queries, automation |
| Test with | Fixlet Debugger / `qna`, or the `qna_eval_client_relevance` MCP tool | console Presentation Debugger, `/api/query?relevance=...`, or the `session_relevance_query` MCP tool |

Session relevance essentials:

```text
(name of it, id of it, last report time of it) of bes computers whose (now - last report time of it > 7 * day)
(name of it, id of it) of bes fixlets whose (name of site of it = "Enterprise Security" and (exists applicable computers of it))
values of results (bes property "OS", bes computers whose (name of it = "HOST01"))
(name of it, state of it, number of results of it) of bes actions whose (now - time issued of it < 1 * day)
names of bes sites
```

Session relevance is the same language (same precedence, same plural rules) with a different
inspector library. Results via REST are limited by the operator's permissions.

## 13. Cross-platform guards

```text
windows of operating system
mac of operating system
unix of operating system                          (true on Linux, AIX, Solaris, HP-UX, and macOS)
name of operating system as lowercase starts with "linux"
x64 of operating system                           (Windows: 64-bit OS)
architecture of operating system                  ("x86_64", "ARM64", "aarch64", ...)
exists keys "..." of native registry              (Windows only; errors elsewhere unless guarded by `windows of operating system` first)
```

Because each `<Relevance>` element is ANDed and evaluated in order, a platform guard in the
first element protects platform-specific inspectors in later elements.

When creating a Fixlet, Task, or Analysis in a BigFix Content Site, inspect every `digest.xml`
from the destination directory up through the repository root, including both. Omit each
object-level `<Relevance>` clause that duplicates a clause those digests will insert for that
object. For example, if a digest inserts `windows of operating system`, leave that guard out
of the source XML and keep the object's own applicability checks.

## 14. Style checklist

- Plural inspectors, `exists`, `whose`. Singular only when uniqueness is guaranteed.
- One concern per `<Relevance>` element. Put any locally authored platform guard first.
- Parentheses around every `|`, every mixed `and`/`or`, every `if ... then ... else` you append to.
- Explicit casts at type boundaries (`as string`, `as version`, `as integer`).
- No float literals, no smart quotes, `%22` for embedded quotes.
- Comments are not supported inside relevance; put explanation in the Fixlet Description or in
  ActionScript `//` comments.
