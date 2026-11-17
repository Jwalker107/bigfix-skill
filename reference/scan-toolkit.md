# Scan toolkit layout (`__MitigationToolkit`)

Some detections can't be expressed in relevance alone: a YARA rule match, a BigFix Inventory
(CIT) scan, a Java-based scanner. Those follow a **two-step pattern**:

1. A **Task** deploys the engine and its inputs, runs the scan, and writes a result file.
2. A **Fixlet** or **Analysis** reads that result file with ordinary file/line relevance.

Relevance never runs the scanner. Anything the Fixlet or Analysis reports is only as fresh as
the last run of the Task, so treat result freshness as part of the detection (see
[Freshness](#freshness) below).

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

// A fresh result file exists                                    (verified form, Linux 2026-11-17)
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

## Freshness

A result file is a cache, and relevance cannot tell a stale one from a current one unless you
make it. Every Fixlet or Analysis reading results should either:

- bound the age (`now - modification time of it < 1 * day`), or
- report the age as its own property so a human can judge it.

Content that returns "no finding" because the scan is three months old is a false negative, and
it is indistinguishable from a healthy machine unless the age is surfaced.

## Open points to confirm per engine

These depend on the engine and the content set, not on the layout, and should be pinned down
before shipping content rather than assumed:

- The exact result file name and format each engine writes into `results`.
- Which component creates the folders (the deploy Task here, or the engine itself).
- Engine exit-code meanings.
- Whether a given engine is available on all target platforms.
