# Scan toolkit layout (`__MitigationToolkit`)

Some detections can't be expressed in relevance alone: a YARA rule match, a BigFix Inventory
(CIT) scan, a Java-based scanner. Relevance never runs a scanner, so the work splits across
several pieces of content that share one on-disk layout.

## The content set

A working scan deployment is four pieces, not one. Splitting them this way means the
engine, the detection logic and the schedule can each change without touching the others.

| Piece | Type | Does |
| --- | --- | --- |
| Deploy signatures | Task | Writes the rule/signature files and creates the folder layout. Stamps a version marker |
| Scan | Task (one per platform) | Delivers the engine, runs it in the background, publishes results |
| Report | Analysis | Reads the result files and exposes them as properties |
| Remove | Task | Deletes the engine folder and everything under it |

Two worked examples ship with this skill:
[`examples/analysis-scan-results.bes`](../examples/analysis-scan-results.bes) (the reporting
Analysis) and [`examples/task-remove-scan-data.bes`](../examples/task-remove-scan-data.bes)
(the cleanup Task). Both are schema-validated and every relevance expression in them was
evaluated on a live client.

**Keep the signatures separate from the scan Task.** Embedding rules in the scan Task means
a rule change forces a new scan Task on every platform, and the rules get copied three times.
A separate deploy Task with a version marker lets you ship rule updates on their own cadence;
the scan Task then requires at least one signature file to be present before it is relevant,
which also enforces the ordering.

Four worked Tasks ship with this skill alongside the two above:
[`task-deploy-scan-signatures.bes`](../examples/task-deploy-scan-signatures.bes) (universal,
writes the rule files and the version marker) and the three platform scan Tasks,
[`task-scan-windows.bes`](../examples/task-scan-windows.bes),
[`task-scan-linux.bes`](../examples/task-scan-linux.bes) and
[`task-scan-macos.bes`](../examples/task-scan-macos.bes). The Linux and macOS pair are worth
reading together: they differ only where BSD `awk` and GNU `awk` do.

### Ship a runbook with the set

The ordering is enforced by relevance - the scan Task is not relevant until a signature file
exists - but that is invisible to an operator looking at a list of Tasks. Write the sequence
down: deploy signatures, activate the Analysis, take the scan action, read the results, remove
when done. Say explicitly which step sets the rescan interval (the action, not the content).

Comments inside the content age badly. Phrase provenance without a count - "the rule files that
come from X are ..." rather than "the three rule sources are ..." - so adding a signature does
not falsify a comment sitting in four other files.

## Default paths

Use these as **the** default locations. Don't invent a new directory per piece of content:
one layout means a single deploy Task, one cleanup Task, and Analyses that work across engines.

The root is the client's data folder - the `__BESData` folder itself:

```text
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\bin
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\signatures
{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\results
```

| Folder | Holds |
| --- | --- |
| `bin` | the engine executable and anything it needs to run, delivered by the deploy Task |
| `signatures` | the engine's input: YARA rules, scanner catalogs/signature files, definitions |
| `results` | the engine's output, which Fixlet and Analysis relevance reads |

`<engine>` names the scan engine. Known values: `yara`, `bigfix-scanner`, `java`. Add new
engines as siblings under `__MitigationToolkit`, with the same three subfolders.

## Signature sets: one namespace per file

Give every signature file its own namespace, named after the file. Rule identifiers then only
need to be unique *within* a file, so two authors can each write `Detect_Version` without a
collision, and a result row can name the file that produced it.

With YARA-X the deploy Task writes one `.yar` per product and the scan Task loads each under
its own name:

```text
yr scan php_detect:<sig>/php_detect.yar java_detect:<sig>/java_detect.yar <target>
```

Pointing the engine at the signatures *directory* instead puts every rule into one global
namespace, where a duplicate identifier is a silent last-one-wins. A duplicate *namespace* is a
fatal usage error - which is the behaviour you want: the scan fails loudly rather than running
with half a signature set.

Carry the namespace into the result row (see "Parsing scan output"), so an operator can tell
"signature deployed, matched nothing" from "signature never deployed".

**`__Global` is a sibling of the site folders, directly under `__BESData`** - not under the
site folder. Verified on Linux (qna, 2026-11-17): `pathname of data folder of client` returns
`/var/opt/BESClient/__BESData`, so

```text
(pathname of it & "/__Global/__MitigationToolkit/yara/bin") of data folder of client
  -> /var/opt/BESClient/__BESData/__Global/__MitigationToolkit/yara/bin
```

Use `\` on Windows and `/` on Unix; relevance does not translate separators, and neither does
ActionScript. Content that targets both writes the path once per platform branch rather than
hard-coding one separator.

Because the toolkit lives under `__Global`, content from any site can read it, and it is not
removed when a single site's content is. It is **not** cleaned up automatically: a deploy Task
that puts files there needs a matching cleanup Task.

## Relevance: reading results

Keep the whole chain plural so it returns nothing - rather than erroring - on a machine that
has never run the scan. A Fixlet whose relevance errors is silently not relevant, which looks
exactly like "clean".

```text
// The results folder exists (plural chain, no error when the toolkit was never deployed)
exists folders "__Global\__MitigationToolkit\yara\results" of data folders of client

// A result file newer than a given age exists                   (verified form, Linux 2026-11-17)
// Useful in an Analysis property, or for a Fixlet that acts on findings.
// Do NOT use this to decide when a scan Task is relevant - see "Freshness" below.
exists files "scan.json" whose (now - modification time of it < 1 * day)
  of folders "__Global\__MitigationToolkit\yara\results" of data folders of client

// A hit was recorded                                            (verified form, Linux 2026-11-17)
exists lines whose (it contains "<match marker>") of files "scan.txt"
  of folders "__Global\__MitigationToolkit\yara\results" of data folders of client

// Count hits
number of lines whose (it contains "<match marker>") of files "scan.txt"
  of folders "__Global\__MitigationToolkit\yara\results" of data folders of client

// Build the path as a string (for ActionScript parameters or an Analysis property)
(pathname of it & "\__Global\__MitigationToolkit\yara\bin") of data folder of client
```

Notes on the forms above:

- `data folders of client` (plural) is the safe spelling mid-chain; `data folder of client`
  is singular and errors where nothing matches. Use the singular only at the end of a chain
  that is already guarded, or where you want a single string.
- `folders "a\b\c" of ...` accepts a multi-level relative path and returns nothing when any
  part is missing - verified.
- Don't use `file "<full path>"`: singular and it errors when the file is absent.

## Analysis properties

An Analysis that reports scan output should make staleness visible rather than hide it:

```text
// Property: last scan time, or a clear marker when there is none
if (exists files "scan.json" of folders "__Global\__MitigationToolkit\yara\results" of data folders of client)
  then (modification time of file "scan.json" of folder "__Global\__MitigationToolkit\yara\results" of data folder of client) as string
  else "no scan result"
```

- Set `EvaluationPeriod` no shorter than the scan's own cadence; re-evaluating a property every
  hour against a result file written weekly just re-reports the same value.
- Report the result **and** its age as separate properties, so a stale row is recognisable in
  the console.

## ActionScript: running a scan

```text
// Create the layout before writing to it; folder create is safe if it already exists
folder create "{pathname of data folder of client}\__Global\__MitigationToolkit\yara"
folder create "{pathname of data folder of client}\__Global\__MitigationToolkit\yara\bin"
folder create "{pathname of data folder of client}\__Global\__MitigationToolkit\yara\signatures"
folder create "{pathname of data folder of client}\__Global\__MitigationToolkit\yara\results"

parameter "tk" = "{pathname of data folder of client}\__Global\__MitigationToolkit\yara"

// Start clean: a stale result file read by a Fixlet is worse than no result file
delete "{parameter "tk"}\results\scan.txt"

waithidden "{parameter "tk"}\bin\yara64.exe" -r "{parameter "tk"}\signatures\rules.yar" "C:\" > "{parameter "tk"}\results\scan.txt"
continue if {exit code of action = 0}
```

- Deliver `bin` and `signatures` content with `prefetch` carrying real `sha1`, `sha256` and
  `size`, exactly as any other download ([actionscript.md](actionscript.md)).
- **Delete the previous result before scanning.** If the engine fails, a leftover file makes the
  next relevance evaluation report an old state as current.
- Redirecting with `>` needs a shell; use `dos` or a `createfile` wrapper script where the
  engine doesn't take an output-file argument.
- Exit codes vary per engine (YARA uses non-zero for some scan outcomes, not only for failure),
  so check the engine's own documented codes before writing `continue if`.
- Long scans: run them from a Task, not as part of a Fixlet's remediation, and keep the Task's
  `SuccessCriteria` as `RunToCompletion`.

## Prove the file reaches the engine before blaming the signature

"The scan finds nothing" has two very different causes: the signature does not match, or the
file never reached the engine. Scanners filter what they read - by extension, by size, by a
magic-byte test - and those filters are usually written with executables in mind. The metadata
files that carry version and vendor strings frequently have no extension at all.

Settle which cause it is by *simulating the filter*, not by reading it:

1. Walk a real installation with the same filter the scan Task applies.
2. Print the list of files that survive it.
3. Check that the file your signature depends on is in that list.

Deny-list and allow-list filters fail in opposite directions and are easy to confuse at a
glance. One we audited read like an executables-only allow-list; it was in fact a deny-list
whose extension test never fired for an extensionless file, so the metadata file had been
scanned all along and the signature itself was at fault.

Do this before editing a signature. Changing a rule to work around a filter problem produces a
rule that is wrong in a way nothing downstream will catch.

## Freshness: report it, don't schedule with it

A result file is a cache, and relevance cannot tell a stale one from a current one. The
tempting fix is to make the scan Task relevant again once the results pass some age
(`not exists files whose(... (now - modification time of it) < 1*day ...)`). **Don't.**

That hard-codes the rescan interval into the content, where an operator cannot see or change
it. Rescan cadence is a deployment decision: it belongs to the action - a reapplying or
scheduled action, with the interval set when the action is taken. Content that also enforces
an interval fights the schedule, and two different answers to "how often" is one too many.

So:

- **The scan Task's relevance says whether a scan is *possible*** - right platform, signatures
  present, no scan already running - not whether one is *due*.
- **The Analysis reports the scan time as its own property**, so a stale row is visible in the
  console and can be filtered on.

Content that returns "no finding" because the scan is three months old is a false negative, and
it is indistinguishable from a healthy machine unless the age is surfaced somewhere.

## What a scan result claims - and what it doesn't

A scan reports what it could read off disk. That is rarely the same granularity a vendor
advisory keys on, and the gap decides whether a match is an inventory row or a verdict.

Worked example. The `java_detect` signature in the shipped examples reads `JAVA_VERSION` from
the JDK `release` file and reports `11.0.33`. Oracle's November 2026 risk matrix lists the
affected build as `11.0.33.0.3`, and on Java 8 distinguishes `8u511b33` from `8u511b33-perf` -
that suffix alone decides whether an 8.1 CVE applies. Neither the patch-set suffix nor the
build qualifier appears in the `release` file, so the scan **cannot** separate an affected
build from a patched one.

That is not a defect, but it has to be stated. The content narrows a large estate to a short
candidate list; a human or a second check confirms. Put that in the Analysis `Description`
rather than leaving an operator to assume a row is a finding:

- Name the field the version came from, so someone else can reproduce it.
- Say what the detection cannot distinguish.
- Say what to run to confirm (`java -version`, the package manager, a vendor-specific check).

Some products cannot be pinned down from disk at all - the OpenJ9 version banner is a `printf`
template, so the update level only exists at runtime. Report the level, flag it as
indeterminate, and do not let the Analysis imply more precision than the file contained.

The same caution applies to scope. A scan finds runtimes; it does not know whether a host is
running the deployment model a given CVE needs. Pair the inventory with the advisory's own
applicability notes instead of treating every version match as in scope.

## Not starting two scans at once

A full-disk scan runs for tens of minutes, so a reapplying action can fire again before the
previous run finishes. Guard it with a marker file in the work folder, written before the scan
starts and removed when it ends:

```text
// in the scan Task's relevance
not exists files whose(name of it = "scan.running" AND (now - modification time of it) < 12*hour)
  of folders "work" of folders "<engine>" of folders "__MitigationToolkit"
  of folders "__Global" of data folders of client
```

The age bound matters: without it, a scan that dies without cleaning up blocks the Task
forever. With it, the marker expires and scanning resumes. This is an age test on a *lock*,
not on a result, so it does not conflict with the rule above.

## Publishing results so a reader never sees half a file

The Analysis may evaluate while a scan is writing. Publish atomically - write under a temp
name in the destination folder, then rename over the stable name:

```text
cp "$f" "$D/.results.text.tmp" && mv -f "$D/.results.text.tmp" "$D/results.text"
```

Write the file a reader needs *first* and the headline file *last*, so that whenever the
headline file looks fresh, everything it refers to is at least as fresh.

**Use stable names for what the Analysis reads.** Engines usually write
`<name>_<host>_<timestamp>.<ext>`; relevance should not have to glob for the newest. Publish
to a fixed filename and keep the timestamped originals in the work folder.

One caution if the engine's own output and the published files share a folder and a prefix: a
glob like `results_*.text` will also match `results_signatures_*.text`. Exclude explicitly
rather than relying on ordering.

## Parsing scan output

Scanner output is typically a header line per match followed by indented detail lines. A
summariser walks it top to bottom and attaches each detail line to the header above it. Two
failure modes follow from that shape.

### A gate that drops records corrupts the records it keeps

If the summariser recognises only *known* record headers, an unrecognised header is skipped -
but its detail lines are not. They attach to the last header the gate did accept and are
reported against the wrong record. The output is not short; it is wrong, and it looks entirely
plausible.

We shipped exactly this. A summariser gated on `^(PHP|Node|Apache)_` met a newly added Java
rule, skipped its header, and credited that rule's version strings to the preceding Apache
match - producing rows naming a real file, a real product and a version belonging to neither.

A dropped row is a missing finding. A mis-attributed row is a *false* finding that survives
review because every field in it is individually real. Treat the second as the more serious
bug, and assume any enumerated gate is producing them until shown otherwise.

### Derive the record key; never enumerate it

Write the gate to recognise the *shape* of a header, then take the product from the header
itself:

```text
# generic: any rule identifier, product = the text before the first underscore
/^([A-Za-z_][A-Za-z0-9_]*:)?[A-Za-z_][A-Za-z0-9_]*/ {
    prod = tolower(rid); sub(/_.*$/, "", prod)
}
```

An enumerated list stops working the moment someone adds a signature, and by the section above
it fails destructively rather than quietly. Keep genuine special cases as named exceptions
*after* the generic rule, never as the rule.

When you widen a gate, diff old output against new over the *old* inputs: a widening should be
byte-identical on everything the previous version already handled. That regression is cheap and
it is the only thing that proves you widened rather than rewrote.

### Accept both output shapes

Whether the engine prints a bare identifier or a namespace-qualified one depends on flags and
version. Accept either - `(?<ns>[A-Za-z_][A-Za-z0-9_]*:)?` - rather than pinning the parser to
the shape you happened to observe once.

### Emit a per-signature count file, not just the matches

Matches alone cannot distinguish "signature deployed, matched nothing" from "signature never
deployed". Write a second file listing every *loaded* signature with its match count, zeros
included, and expose it as its own Analysis property.

### Row cardinality is a property of the product

One install does not always mean one row. IBM Semeru ships the same VM under `bin/default` and
`bin/compressedrefs`, so a correct scan reports it twice. Work out the expected cardinality per
product and write it down; otherwise the first duplicate gets "fixed" with a dedupe that then
hides a real second copy.

## One Task for every platform

Where the work is pure ActionScript - deploying files, deleting folders - a single Task can
cover Windows and Unix. Take the path separator from relevance:

```text
parameter "sep" = "{if (windows of operating system) then "\" else "/"}"
parameter "engine_folder" = "{pathname of data folders of client}{parameter "sep"}__Global{parameter "sep"}__MitigationToolkit{parameter "sep"}<engine>"
```

Scan Tasks still need to be per-platform, because the scanner invocation and the host script
language differ.

## Creating the layout

`folder create` makes one level at a time and is not recursive, so create each level in turn
and guard each one - the Task may rerun after a version bump:

```text
if {not exists folders "__MitigationToolkit" of folders "__Global" of data folders of client}
	folder create "{parameter "toolkit_root"}"
endif
```

`folder delete` **is** recursive, which is what makes a one-line removal Task possible:

```text
folder delete "{parameter "engine_folder"}"
```

Give the content set a removal Task. Nothing under `__Global` is cleaned up automatically, and
a scan engine plus its results is the kind of thing that sits on disk for years otherwise. Make
it relevant only when the folder exists, delete just that engine's folder so other engines
under `__MitigationToolkit` survive, and consider `SuccessCriteria Option="OriginalRelevance"`
so a partial delete reports as failed rather than completed.

## Open points to confirm per engine

These depend on the engine and the content set, not on the layout, and should be pinned down
before shipping content rather than assumed:

- The exact result file name and format each engine writes into `results`.
- Which component creates the folders (the deploy Task here, or the engine itself).
- Engine exit-code meanings.
- Whether a given engine is available on all target platforms.
- **Which files the engine's own filter admits** - extension, size and magic-byte tests decide
  whether the file your signature targets is ever read. Simulate the filter over a real
  install; do not infer it from the code.
- Whether the engine prints rule identifiers bare or namespace-qualified, and under which flags.
- The granularity the engine can report versus the granularity your advisory source keys on.
