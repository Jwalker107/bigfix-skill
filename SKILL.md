---
name: bigfix-skill
description: Author, review, debug, and validate HCL BigFix content - Relevance (client and session), ActionScript, and BES XML Fixlets, Tasks, Analyses, and Baselines - with schema validation against BES.xsd and worked examples. Use whenever a request mentions BigFix, BES, Relevance, ActionScript, Fixlet, Task, Analysis, Baseline, .bes files, qna, the Fixlet Debugger, client settings, the BigFix REST API, regular expressions in relevance (regex, posix regex, perl regex, case insensitive regex, matches, parenthesized part), JSON in relevance (json of, path, paths, JSONPath), content that runs a scan (YARA, BigFix Scanner, Java engines under __MitigationToolkit) and reads its results, or relevance that queries the BigFix Scanner SQLite cache (bf-scanner.db, sqlite database inspector).
license: MIT
metadata:
  version: "2.8.0"
  schema: BES.xsd from BES Console 11.0.7.61
  verified: Relevance semantics marked (verified) were evaluated on developer.bigfix.com on 2026-11-04; the data-folder and scan-toolkit relevance forms on 2026-11-17; the BigFix Scanner (bf-scanner.db) queries with qna on Windows 11, client 11.0.6.137, on 2026-11-24. The six scan examples are schema-validated; their scan engines were not executed during authoring. reference/regex.md and examples/regex/ are adapted from jgstew/bigfix-content relevance/RegEx, whose matrix was produced on 2026-12-07 with qna 10.0.16.61 and 11.0.7.61 on macOS arm64/x86_64, Debian 12 and Windows; those runs were not reproduced here. The one-definition-per-path rule for ActionScript `parameter` names is from a failed action on a client, 2026-12-10; the `whose` scoping rule was verified with a client query against literal JSON on 2026-12-10
---

# BigFix Content Authoring

You write and review HCL BigFix Relevance, ActionScript, and BES XML. The language rules
below are the ones that cause most real-world failures. The `reference/` files hold the full
detail; read the one you need rather than guessing.

## Sub-skills

Hand off to a sub-skill when the task is in its territory; read its `SKILL.md` first.

| Sub-skill | Use it when |
| --- | --- |
| `skills/bigfix-console-authoring-skill` | The task involves a **Console Dashboard or Wizard**: a `.ojo` file, presentation relevance (`<?relevance ?>`, `EvaluateRelevance`, `Relevance`), `UIHooks`, `DefaultPage`, `linkpage:`, `TheDataStore`, dashboard variables, `wizards.js`, or a presentationfied Fixlet/Task/Analysis description. These render only in the Windows Console, not in WebUI or BFUI. Relevance, ActionScript and the `.bes` XML such a dashboard imports stay here. |

## Workflow

1. **Pick the object type.** Fixlet = detect a problem and fix it (relevance becomes false
   after the fix). Task = do work (install, script, collect). Analysis = report values. See
   `reference/bes-xml.md` "Which object type?".
2. **Write relevance plural-first.** Every expression must evaluate without error on machines
   where the thing is missing. For a new Fixlet, Task, or Analysis, check for `digest.xml` in the
   destination directory and every ancestor through the repository root, inclusive. If any are
   present, treat the destination as part of a BigFix Content Site and omit any `<Relevance>`
   clause that an applicable digest will insert. Put any platform guard the object itself needs
   in its first `<Relevance>` element. See `reference/relevance.md` and `reference/inspectors.md`.
3. **Write ActionScript with guards.** Downloads first with real hashes, `waithidden`,
   `continue if {exit code of action = 0}`, restart marker paired with `not pending restart`.
   Command reference in `reference/actionscript.md`.
4. **Wrap in BES XML in schema order** (Title, Description, Relevance..., Category, ...,
   MIMEField, Domain, then DefaultAction/Action or Property). Use CDATA for Description,
   Relevance, ActionScript, Property. Element tables in `reference/bes-xml.md`.
5. **Validate** against `schemas/BES.xsd` before handing anything over:
   - `python scripts/validate_bes.py <file.bes>` (needs `pip install -r requirements.txt`, i.e. lxml;
     adds lint for relevance/ActionScript)
   - `pwsh -File scripts/Validate-Bes.ps1 <file.bes>` (no dependencies)
   - `bf-root-server`, when present: `validate-bes-xml`, `search-inspectors`,
     `qna-eval-client-relevance` (client relevance on lab targets), `session-relevance-query`.
     Prefer it over the `bigfix-root-mcp` MCP server, which offers the same tools under
     snake_case names; use the MCP only when the prompt asks for it.
6. **Report** what was validated and how, what was only type-checked or reviewed by hand, and
   what still needs a lab endpoint. Never claim an untested action works.

## Relevance rules that matter

- **Plural inspectors by default**: `files`, `keys`, `values`, `services`. Singular forms error
  when zero or multiple objects match, and a Fixlet whose relevance errors is silently not relevant.
- **`whose` filters the expression immediately before it.** `A of B whose (f)` is `A of (B whose (f))`:
  the filter runs against `B`, never against the results of `A`. To filter what `A` returns, put
  `whose` straight after `A` - `A whose (f) of B` (preferred) - or group it - `(A of B) whose (f)`.
  The classic miss is JSON: `elements of (paths "$.list" of json of ...) whose (...)` filters the
  paths, not the array elements, and is silently false or errors. Write
  `elements whose (...) of (paths "$.list" of json of ...)`.
- **`exists` / `not exists`** turn plurals into booleans. Inside `whose (...)`, use
  `exists values "Name" whose (it as string = "x") of it`, never `value "Name" of it as string = "x"`.
- **Precedence (verified)**: `as` casts bind tighter than arithmetic and `&`
  (`(2 + 3) as string`, not `2 + 3 as string`); `&` binds tighter than `=`; `|` binds tighter
  than comparisons and needs a *singular* left side, so write `(expr) | fallback`; `not` binds
  tighter than `=`, so write `not (a = b)`; `and` binds tighter than `or`; `,` binds tighter than
  `;`; `if/then/else` is loosest. Parenthesize anything mixed.
- **No float literals**: `3.5` is a parse error; use `"3.5" as floating point`.
- **Versions compare only the components both sides have**: `"1.2.3" as version = "1.2" as
  version` is true and `>` is false. Use `>=` for "at least", pad with `.0` for equality.
- **Regex**: three families, three engines - `regex` (all clients, **OS-native on UNIX**),
  `posix regex` (11.0.3+), `perl regex` (Windows 10.0.8+, UNIX 11.0.0+). Default to plain
  `regex` in the portable subset: `[0-9]` not `\d`, `[[:space:]]` not `\s`, `[[:alnum:]_]` not
  `\w`, and `(^|[^[:alnum:]_])WORD([^[:alnum:]_]|$)` not `\b` - those shorthands are **silently
  false** on macOS, and `\d` on Linux too. `matches` counts one match per *starting position*
  (`"[0-9]+"` on `"1 22 333"` gives 6, not 3); use `first matches` to count matching strings.
  `posix regex` / `perl regex` on a client that lacks them is an undefined operator that
  `| fallback` cannot trap - guard with `if (version of client >= "...") then ... else ...`.
  Read `reference/regex.md` before writing any non-trivial pattern.
- **JSON**: `path` / `paths "<jsonpath>" of json of "<string>"`. Only plain keys and literal
  integer indexes work: slices, `[*]`, `..`, `[(...)]` and `[?(...)]` all fail at evaluation
  (`NotANumeral` / `InvalidJSONPath`). Count with `number of elements of`, then build each index
  path as a string. Read `reference/json.md`.
- **Strings**: `%22` for an embedded quote, `%0a` newline. Backslashes in paths are literal.
- **Registry**: `native registry` for the OS view; `(x64 registries; x32 registries)` for
  installed-software scans; `HKLM\...` paths; `as integer` for DWORDs.
- **Client vs session relevance** are different inspector libraries with the same grammar.
  Session relevance (`bes computers`, `bes fixlets`) runs on the server, never on an endpoint.

## ActionScript rules that matter

- Downloads (`prefetch` / `begin prefetch block`) come before any other executable command and
  carry `sha1`, `sha256`, and `size` computed from the real file. Never invent a hash.
- `waithidden` for installers and scripts; quote paths with spaces; check `exit code of action`.
- `action uses wow64 redirection false` before touching Program Files or `HKLM\SOFTWARE` from the
  32-bit agent; `regset64` when you must hit the 64-bit hive explicitly.
- `createfile until <TOKEN>` + `delete target` + `move __createfile target`; `{{` for a literal brace.
- `setting "Name"="Value" on "{parameter "action issue date" of action}" for client`.
- `action requires restart "<marker>"` paired with relevance `not pending restart "<marker>"`.
- Secrets only via `SecureParameter` and `override` blocks; never in `createfile`, `appendfile`, or logs.
- **A `parameter` name is defined once per executed path.** Re-assigning one - straight-line, or
  before an `if` and again inside it - fails on the client with
  `Command failed (parameter add exists) parameter "name" = "value"` and the action stops. Set a
  value that depends on a condition inside `if` / `else` / `endif`, one assignment per branch. To
  track state as the action progresses, use new names (`progress_1`, `progress_2`, ...).
- Comments with `//` explain why. One command per line.

## BES XML rules that matter

- Root `<BES>` with `xsi:noNamespaceSchemaLocation="BES.xsd"`; validate against `schemas/BES.xsd`.
- Element order is strict; `Title`, `Description`, and at least one `Relevance` are required.
- `DefaultAction ID="Action1"` with `ActionScript MIMEType="application/x-Fixlet-Windows-Shell"`
  (that MIME type is right on Linux and macOS too).
- `SuccessCriteria Option` is one of `RunToCompletion`, `OriginalRelevance`, `CustomRelevance`.
  Fixlets use `OriginalRelevance`; Tasks use `RunToCompletion`.
- Analysis `Property` has required `Name` and unique positive-integer `ID`; optional
  `EvaluationPeriod` such as `PT1H` or `P1D`.
- `Domain` is four ASCII characters (`BESC` for custom content). `SourceReleaseDate` is `YYYY-MM-DD`.

## Scan-based detections

Detections that need a scanner (YARA, BigFix Scanner, a Java engine) split in two: a **Task**
runs the scan and writes a result file, then a **Fixlet or Analysis reads that file**.
Relevance never runs a scan. Default to this layout - don't invent a per-content directory:

```text
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\bin
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\signatures
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\results
```

`<engine>` is `yara`, `bigfix-scanner`, `java`, or another engine added as a sibling.
`pathname of data folder of client` **is** the `__BESData` folder (verified: Linux returns
`/var/opt/BESClient/__BESData`), so `__Global` sits beside the site folders, not inside one.

A working deployment is four pieces: a Task that deploys the signatures, a scan Task per
platform, an Analysis that reports the results, and a Task that removes the lot. Read results
with a fully plural chain, and report the scan time as a property rather than gating the scan
Task's relevance on result age - the rescan interval belongs to the action's schedule, not to
the content.

Three rules that cause real damage when ignored, all detailed in `reference/scan-toolkit.md`:

- **Never enumerate known products in the summariser.** A gate that skips unrecognised record
  headers does not merely drop them - their detail lines attach to the last header it accepted
  and are reported against the wrong record. That is a false finding in which every field is
  individually real. Derive the key from the record instead.
- **Give each signature file its own namespace**, so identifiers only need per-file uniqueness
  and a collision fails loudly rather than silently.
- **State what the detection cannot distinguish.** A scan narrows the candidate set; it rarely
  confirms. Where the on-disk version is coarser than the advisory's (`11.0.33` vs
  `11.0.33.0.3`), say so in the Analysis Description.

Full patterns, plus six worked examples covering all four pieces, in
`reference/scan-toolkit.md`.

## BigFix Scanner results

Where the BigFix Scanner service is running, it keeps a SQLite cache of installed packages and
scanned files that relevance can query directly - no scan Task of your own. Gate on:

```text
exists sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

then query the `api_*` views with `rows of statements "<SQL>" of sqlite databases of ...`.
Address fields with `column <n> of it as string` (never split the row text on commas), write a
SQL `%` wildcard as `%25`, and filter in SQL rather than in `whose`. A row is what the Scanner
saw at its last pass: confirm a file with `files (it)` before acting on it. View columns, the
Windows access note for testing, and worked queries with output are in
`reference/bigfix-scanner.md`.

## Files in this skill

| Path | Use it for |
| --- | --- |
| `reference/relevance.md` | grammar, types, verified precedence, error handling, versions, strings, session relevance |
| `reference/regex.md` | the three regex families (`regex`, `posix regex`, `perl regex`): which to pick, the per-OS portability matrix, word boundaries without `\b`, overlapping-match counting, version guards, non-ASCII limits, matching inside JSON |
| `reference/json.md` | `json of` / `path` / `paths`: working JSONPath forms with real answers, the unsupported ones (slice, wildcard, `..`, script, filter) and their errors, last-element and per-index workarounds |
| `reference/inspectors.md` | copy-ready client relevance by domain (OS, registry, files, services, WMI, Linux, macOS) and session relevance |
| `reference/actionscript.md` | every common command with syntax, download/exit-code/restart patterns, cross-platform scripts |
| `reference/bes-xml.md` | element order tables, MIME fields, encoding rules, validation and import |
| `reference/scan-toolkit.md` | the `__MitigationToolkit` bin/signatures/results layout, running a scan from a Task, parsing its output safely, and reading results in Fixlet or Analysis relevance |
| `reference/bigfix-scanner.md` | querying the BigFix Scanner cache (`bf-scanner.db`) with the `sqlite database` inspector: the existence check, the `api_package_data` and `api_fsmon_*` views, worked queries with real output |
| `reference/common-gotchas.md` | the mistakes that come up most often, with the correct form beside each |
| `schemas/BES.xsd` | the schema (BES Console 11.0.7.61) |
| `scripts/validate_bes.py`, `scripts/Validate-Bes.ps1` | validators (Python one needs `requirements.txt`; PowerShell one has no dependencies) |
| `examples/fixlet-windows-rdp-nla.bes` | Fixlet: registry remediation with `OriginalRelevance` |
| `examples/task-install-7zip-x64.bes` | Task: prefetch block with real hashes, MSI exit codes, restart marker |
| `examples/analysis-client-health.bes` | Analysis: eleven plural-safe cross-platform properties |
| `examples/analysis-scan-results.bes` | Analysis: reports a scanner's output generically, one result per row via `tuple string` |
| `examples/task-remove-scan-data.bes` | Task: one universal action for all platforms, recursive `folder delete`, `OriginalRelevance` |
| `examples/task-deploy-scan-signatures.bes` | Task: universal signature deployment - guarded `folder create`, `createfile` rule files with doubled braces, version marker |
| `examples/task-scan-windows.bes` | Task: PowerShell scan host - generic rule gate, per-signature counts, atomic publish, concurrency marker |
| `examples/task-scan-linux.bes` | Task: shell + `awk` scan host, the same contract as the Windows one |
| `examples/task-scan-macos.bes` | Task: the Linux scan Task adjusted for BSD `awk` - read the two side by side |
| `examples/regex/` | runnable Fixlet Debugger `.qna` files per regex family, with real qna answers; the `examples_<os>.qna` files hold the cases whose answer differs by OS |
| `skills/bigfix-console-authoring-skill/` | sub-skill: Console Dashboards and Wizards (`.ojo`), presentation relevance, the console JavaScript API, `BESOJO.xsd` and a `.ojo` validator |

## When you cannot verify

Say so. Schema validation proves the XML is well-formed BES content; it does not prove the
relevance or the ActionScript work. If you had no qna target, Fixlet Debugger, or lab endpoint,
label the content "schema-validated, not endpoint-tested" and list the inspectors or commands
that most need a live test.
