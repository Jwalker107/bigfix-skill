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
