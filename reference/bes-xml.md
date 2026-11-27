# BES XML (.bes) Structure and Validation

A `.bes` file is an XML document whose root is `<BES>` and which validates against
`schemas/BES.xsd` (copied from BES Console 11.0.7.61; the schema has no target namespace).
Everything the console imports or exports, and everything you POST to the REST API
`/api/fixlets/custom/<site>`, `/api/tasks/custom/<site>`, `/api/analyses/custom/<site>`, and
`/api/baselines/custom/<site>`, uses this format.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<BES xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="BES.xsd">
  <Fixlet> ... </Fixlet>          <!-- one or more of: Fixlet, Task, Analysis, Baseline, ComputerGroup,
                                       SingleAction, SourcedFixletAction, MultipleActionGroup, ... -->
</BES>
```

## Which object type?

| You want to... | Use | Success criteria default |
| --- | --- | --- |
| Detect a problem and fix it; relevance becomes false when fixed | **Fixlet** | `OriginalRelevance` (fixed = no longer relevant) |
| Perform work that does not make relevance false (install, run a script, collect data) | **Task** | `RunToCompletion` |
| Report values per computer (no action) | **Analysis** (one or more `Property`) | n/a |
| Deploy several Fixlets/Tasks in order as one action | **Baseline** | per component |
| Define computer membership by relevance | **ComputerGroup** | n/a |
| Issue an action by API without a Fixlet | **SingleAction** / **SourcedFixletAction** | n/a |

## Element order (schema is strict about order)

### Fixlet and Task (`FixletWithActions`)

| # | Element | Required | Notes |
| --- | --- | --- | --- |
| 1 | `Title` | yes | 1-255 chars |
| 2 | `Description` | yes | HTML allowed; wrap in `<![CDATA[ ... ]]>` |
| 3 | `Relevance` (1..n) **or** `GroupRelevance` | yes | each `Relevance` is ANDed, evaluated in order |
| 4 | `Category` | no | free text, e.g. "Software Distribution" |
| 5 | `WizardData` | no | console wizards only |
| 6 | `DownloadSize` | no | bytes, non-negative integer |
| 7 | `Source` | no | e.g. "Internal", vendor name |
| 8 | `SourceID` | no | your tracking id |
| 9 | `SourceReleaseDate` | no | `YYYY-MM-DD` |
| 10 | `SourceSeverity` | no | e.g. "Critical", "Important", "Moderate", "Low" |
| 11 | `CVENames` | no | space-separated |
| 12 | `SANSID` | no | |
| 13 | `MIMEField` (0..n) | no | `Name`/`Value` pairs, see below |
| 14 | `Domain` | no | exactly 4 ASCII chars; `BESC` for custom content |
| 15 | `Delay` | no | `PT…` duration |
| 16 | `DefaultAction` | no | one; attribute `ID` required (`Action1`) |
| 17 | `Action` (0..n) | no | additional actions, each with unique `ID` (`Action2` ...) |

Attribute on `Fixlet`/`Task`: `SkipUI="true|false"` (optional).

### `DefaultAction` / `Action` (`FixletAction`)

| # | Element | Required | Notes |
| --- | --- | --- | --- |
| 1 | `Description` with `PreLink`, `Link`, `PostLink` | no | "Click **here** to ..." text; all three children required if present |
| 2 | `ActionScript` | yes | attribute `MIMEType`, default `application/x-Fixlet-Windows-Shell`; wrap in CDATA |
| 3 | `SuccessCriteria` | no | attribute `Option` = `RunToCompletion` \| `OriginalRelevance` \| `CustomRelevance`; element text holds the custom relevance |
| 4 | `SuccessCriteriaLocked` | no | boolean |
| 5 | `Settings` | no | `ActionSettings`: reapply, retry, time range, messages, etc. |
| 6 | `SettingsLocks` | no | |

`ActionScript` MIME types: `application/x-Fixlet-Windows-Shell` (BigFix ActionScript, every
platform) and `application/x-sh` (a raw shell script executed by `/bin/sh`). The console also
offers other script types (AppleScript, PowerShell); copy their MIME type from a console
export before using them.

### Analysis

Same as Fixlet elements 1-15 (no actions), followed by:

| Element | Attributes | Notes |
| --- | --- | --- |
| `Property` (0..n) | `Name` (required, 1-255), `ID` (required positive integer, unique within the analysis, never reuse), `EvaluationPeriod` (optional, `P1D`, `PT1H`, `PT15M` ...), `KeepStatistics` (optional boolean) | text is the client relevance |

Attribute on `Analysis`: `AutoActivate="true"` activates on import.

`EvaluationPeriod` pattern: `P([0-9]+D)?(T([0-9]+H)?([0-9]+M)?([0-9]+S)?)?`. Use `P1D` for
near-static values, `PT1H` or `PT15M` for state operators watch. Omit for the default (varies by
version; roughly every report cycle).

### Baseline (summary)

`Title`, `Description`, `Relevance`*, `Category`, `Source`, `SourceID`, `SourceReleaseDate`,
`SourceSeverity`, `CVENames`, `SANSID`, `MIMEField`*, `Domain`, `Delay`, then
`BaselineComponentCollection` > `BaselineComponentGroup`* > `BaselineComponent`* with attributes
`Name`, `IncludeInRelevance`, `SourceSiteURL`, `SourceID`, `ActionName` and children
`ActionScript`, `SuccessCriteria`, `Relevance`. Export an existing baseline from the console
for a template; the ordering inside components is version-sensitive.

## Encoding rules

- Declare `encoding="UTF-8"` and save as UTF-8. Console exports often start with a BOM; the
  schema does not care, but keep files consistent (the workspace uses CRLF for `.bes`).
- Put `Description`, `Relevance`, `ActionScript`, and `Property` text in `<![CDATA[ ... ]]>` so
  `<`, `>`, `&`, and quotes need no escaping. If you do not use CDATA, escape `&` as `&amp;`,
  `<` as `&lt;`, and `"` as `&quot;` (console exports do the latter).
- `]]>` cannot appear inside CDATA. Split it: `]]]]><![CDATA[>`.
- Whitespace inside `ActionScript` is significant: one command per line, no indentation
  requirements, but avoid leading tabs inside `createfile` content you do not want in the file.
- `Title`, `Category`, `Source*`, `MIMEField` values are `normalizedString`: no line breaks.

## MIME fields worth knowing

| Name | Value | Purpose |
| --- | --- | --- |
| `x-fixlet-modification-time` | `Wed, 04 Nov 2026 18:00:00 +0000` (RFC 2822) | console "last modified" |
| `x-fixlet-source` | free text | origin wizard/tool |
| `action-ui-metadata` | JSON | console UI hints for parameters (wizard-generated) |
| `x-relevance-evaluation-period` | duration | per-Fixlet relevance evaluation period (newer agents) |

## Validation

Schema (authoritative):

```bash
# Python (needs lxml)
python .agents/skills/bigfix-skill/scripts/validate_bes.py path/to/file.bes
python .agents/skills/bigfix-skill/scripts/validate_bes.py --strict examples/    # warnings fail too
```

```powershell
# PowerShell, no dependencies
pwsh -File .agents/skills/bigfix-skill/scripts/Validate-Bes.ps1 path/to/file.bes
```

The Python script adds advisory lint: empty relevance, unbalanced `( )` and `{ }`, prefetch lines
missing hashes or sizes, downloads after executable commands, unknown ActionScript commands,
duplicate Analysis property IDs/names, and Fixlets using `RunToCompletion`.

If the `bf-root-server` command line tool is available, `validate-bes-xml` validates the same way
without any local tooling, `search-inspectors` checks inspector names, `qna-eval-client-relevance`
evaluates client relevance on lab targets, and `session-relevance-query` runs session relevance.
The `bigfix-root-mcp` MCP server offers the same four under snake_case names; prefer the command
line tool, and use the MCP only when the prompt asks for it.

Schema validation does **not** check relevance or ActionScript syntax. Evaluate relevance with
qna / Fixlet Debugger / `bf-root-server`, and test actions on a lab endpoint before production.

## Import

- Console: File > Import, pick the `.bes`, choose the custom site.
- REST: `POST https://<server>:52311/api/fixlets/custom/<SiteName>` (Tasks: `/api/tasks/custom/`,
  Analyses: `/api/analyses/custom/`) with the `.bes` body; the response contains the new ID.
  Use an operator with write permission to the site; keep credentials out of scripts
  (`<BES_USER>`, `<BES_PASSWORD>` placeholders, environment variables, or a secrets manager).
