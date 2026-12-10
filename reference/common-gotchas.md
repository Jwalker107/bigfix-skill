# BigFix Common Gotchas and Best Practices

Real-world lessons learned from authoring BigFix content. Use this when writing Fixlets, Tasks, and Analyses that reference client paths, embed scripts, or handle escaping.

## Client Paths and Installation Directories

### Correct Inspector for BESClient Binary

**WRONG:**
```actionscript
parameter "BesExe" = "{pathname of main application}"    // NOT A VALID INSPECTOR
parameter "BesExe" = "{pathname of client folder of current site}\BESClient.exe"  // WRONG PATH
```

**CORRECT:**
```actionscript
parameter "BesExePath" = "{pathname of storage folder of client}\BESClient.exe"
```

### Path Resolution (Windows Default)

| Inspector | Resolves to | Use for |
| --- | --- | --- |
| `pathname of storage folder of client` | `C:\Program Files (x86)\BigFix Enterprise\BES Client` | **BESClient.exe and other binaries** |
| `pathname of client folder of current site` | `C:\Program Files (x86)\BigFix Enterprise\BES Client\__BESData\<sitename>` | `__Download` folder, site-specific temp files |
| `pathname of data folder of client` | `C:\Program Files (x86)\BigFix Enterprise\BES Client\__BESData` | Cross-site data: `__Global\Logs`, the `__Global\__MitigationToolkit` scan layout |

**Why this matters:** `pathname of client folder of current site` resolves to a site-specific subdirectory, not the installation root. If you append `\BESClient.exe` to it, the path will be incorrect.

**`__Global` hangs off the data folder, not the site folder.** Write
`{pathname of data folder of client}\__Global\Logs`, never
`{pathname of client folder of current site}\__Global\Logs` - the latter resolves to
`__BESData\<sitename>\__Global\Logs`, which is not where other content looks. Verified on Linux
(qna, 2026-11-17): `pathname of data folder of client` returns `/var/opt/BESClient/__BESData`.

---

## `whose` Filters the Expression Before It

`A of B whose (f)` filters `B`, not the results of `A`. For a JSON array, `elements of (paths ...)
whose (...)` filters the paths and is silently false (or errors), so the Fixlet is never relevant.
Put `whose` directly after what you filter: `elements whose (...) of (paths ...)`, or group it:
`(elements of (paths ...)) whose (...)`. Detail and verified results: `relevance.md` "Where
`whose` binds".

**WRONG:**
```text
exists (elements of (paths "$.mitigations" of json of files "r.json" of folders "results" of data folders of client) whose (exists (paths "$.state" of it) whose (it as string = "active")))
```

**CORRECT:**
```text
exists (elements whose (exists (paths "$.state" of it) whose (it as string = "active")) of (paths "$.mitigations" of json of files "r.json" of folders "results" of data folders of client))
```

---

## A `parameter` Can Be Defined Only Once

Reassigning a `parameter` that was already defined on the executed path - including once before
an `if` and again inside it - fails the action on the client with
`Command failed (parameter add exists) parameter "name" = "value" (action: <id>)`. A conditional
value goes in `if` / `else` / `endif`, one assignment per branch; progress that changes over time
takes a new name per step. Full detail and examples: `actionscript.md` section 9.

**WRONG:**
```actionscript
parameter "SRC" = "{parameter "RFILE"}"
if {not exists file (parameter "RFILE")}
	parameter "SRC" = "{parameter "WORK"}\empty.json"      // second definition: action fails here
endif
```

**CORRECT:**
```actionscript
if {not exists file (parameter "RFILE")}
	parameter "SRC" = "{parameter "WORK"}\empty.json"
else
	parameter "SRC" = "{parameter "RFILE"}"
endif
```

---

## Brace Escaping in ActionScript

### The Rules (Verified)

| Context | Escape as | Why | Example |
| --- | --- | --- | --- |
| Literal `{` outside relevance | `{{` | Prevent ActionScript from interpreting it as start of substitution | PowerShell function: `function Foo {{` |
| Literal `}` outside relevance | (no escape) | Not inside `{...}`, so no escaping needed | PowerShell block end: `}` |
| Literal `}` inside relevance | `}}` | Prevent premature end of `{relevance}` | `{value where (it contains "x}}y")}` |
| Literal `{` or `}` in string literal | `%7b` / `%7d` | Inside quoted strings within relevance | `{"message%7bkey%7d"}` |

### The brace that bites: comments and regex quantifiers

The rule applies to **every** literal `{` in the body, not just to code. Two places
it gets missed, both seen in real content:

| Where | Wrong | Right |
| --- | --- | --- |
| Prose in a comment | `# ({0,2}): awk has no intervals` | `# ({{0,2}): awk has no intervals` |
| A regex quantifier | `/[A-Za-z]{3,50}/` | `/[A-Za-z]{{3,50}/` |

A stray `{` in a comment is the nastier of the two: the script still looks fine in
the editor, nothing fails at authoring time, and the schema validator passes - the
agent only mangles the file when the action runs on an endpoint.

**Audit instead of eyeballing.** Strip every `{{` from the ActionScript body and
look at what `{` remains; each survivor must be a relevance substitution:

```powershell
$body = [regex]::Match([IO.File]::ReadAllText($bes),
    '(?s)<ActionScript[^>]*><!\[CDATA\[(.*?)\]\]></ActionScript>').Groups[1].Value
($body -replace '\{\{','') -split "`n" | Select-String '\{'
```

Equivalently, scan for runs of consecutive `{`: an even-length run is a correctly
doubled literal, an odd-length run contains a substitution - and if it is not one
of `{parameter`, `{pathname`, `{name of`, `{id of action`, `{not exists`, `{if (`
and friends, it is a bug.

### Pattern: PowerShell with Function and Try-Catch

**WRONG (escaped closing braces):**
```actionscript
function Write-Log ($Message) {{
    Write-Host $Message
}}  // <- WRONG: closing brace does not need escaping

try {{
    # code
}}  // <- WRONG: closing brace does not need escaping
catch {{
    # error handling
}}  // <- WRONG: closing brace does not need escaping
```

**CORRECT (opening braces escaped, closing braces literal):**
```actionscript
function Write-Log ($Message) {{
    Write-Host $Message
}

try {{
    # code
} else {{
    # alternative
}
catch {{
    # error handling
}
```

### Why This Works

1. ActionScript processes the line looking for `{relevance}` substitutions
2. `{{` is recognized as an escaped brace → converts to literal `{` for PowerShell
3. `}` closing the PowerShell block is **not** inside a `{...}` substitution → no escaping needed
4. When the PowerShell script runs, it receives the correct syntax with single braces

### Known false positive: `scripts/validate_bes.py` "unbalanced { } substitution braces"

The Python linter's per-line brace check (`lint_actionscript` in `validate_bes.py`) strips `{{`/`}}`
pairs then requires the remaining `{`/`}` on **that single line** to balance. A correctly-escaped
multi-line PowerShell block — `{{` opening a block on one line, a bare unescaped `}` closing it on
a *different* line — will trigger `unbalanced { } substitution braces` even though the escaping is
correct. **Do not "fix" this by adding a second `}` (i.e. `}}`) on the closing line** — that
reintroduces the bug this document exists to prevent (a real extra brace lands in the generated
`.ps1` file and breaks PowerShell syntax). Treat this specific warning as informational noise when
every `{{` you intentionally wrote is a block-opening brace and every bare `}` is that block's
closer. Confirm by reading the schema-validation result (`OK`) and, where possible, by executing
the generated script on a test endpoint.

---

## Regex in Relevance

The three failures below are the ones that reach production, because none of them raises an
error at authoring time. Full detail, matrices and worked patterns are in
[`regex.md`](regex.md).

| Trap | Wrong | Right |
| --- | --- | --- |
| Backslash shorthands in plain `regex` | `regex "\d{4}"` - **silently false** on macOS and Linux | `regex "[0-9]{4}"` |
| `\b` word boundary in plain `regex` | `regex "\bcat\b"` - silently false on macOS | `regex "(^\|[^[:alnum:]_])cat([^[:alnum:]_]\|$)"` |
| Inline case flag | `regex "(?i)abc"` - an error on every OS | `case insensitive regex "abc"` |
| Counting occurrences | `number of matches (regex "[0-9]+") of "1 22 333"` = **6** | `number of matches (regex "(^\|[^0-9])[0-9]+")` = 3, or `number of first matches` to count matching lines |
| Guarding a new inspector | `(... perl regex ...) \| false` - does **not** trap an undefined operator | `if (version of client >= "11.0") then (... perl regex ...) else (... portable regex ...)` |
| Assuming the docs | `case insensitive posix regex` is documented from 11.0.3 | It was **not defined** on any tested 11.0.7 client; lowercase the subject instead |

**"Silently false" is the whole problem.** A pattern that uses `\d`, `\s`, `\w` or `\b` under
plain `regex` does not error on macOS - it just never matches, so the Fixlet is quietly not
relevant and the Analysis quietly reports nothing. Test every new pattern against a string that
*should* match, one that *should not*, and one containing non-ASCII text, on each target OS.

Inside `whose (...)`, a regex error **silently drops the item** rather than failing, so a
filtered count comes back too low with nothing to show for it. Use a plural
`number of matches (regex ...) of <strings>` when you want the error to surface.

---

## Real-World Example: WDAC/AppLocker Configuration

See: `site_BigFix_Management/Fixlets/100-windows/10020 - WDAC - Configure BESClient as Managed Installer.bes`

**Key patterns:**
- Uses `pathname of storage folder of client` to find BESClient.exe
- Embeds PowerShell with proper brace escaping
- Extracts Authenticode publisher info dynamically
- Creates AppLocker policy XML and merges it via PowerShell
- Verifies configuration with extended attributes

---

## Checklist: Before Validating a .bes File

- [ ] **Paths:** Using `pathname of storage folder of client` for binaries, `pathname of client folder of current site` for site-specific files?
- [ ] **Brace escaping:** Opening braces in code blocks escaped as `{{}`? Closing braces left as `}`?
- [ ] **Relevance:** Plural inspectors used by default? Platform guard in first `<Relevance>`?
- [ ] **Regex:** POSIX classes instead of `\d` / `\s` / `\w` / `\b`? `case insensitive regex` instead of `(?i)`? Any `posix regex` / `perl regex` behind an `if (version of client >= ...)` guard?
- [ ] **Exit codes:** `continue if {exit code of action = 0}` after installers?
- [ ] **Restart marker:** Paired with relevance `not pending restart`?
- [ ] **Schema:** Validated with `Validate-Bes.ps1` or `validate_bes.py`?

