# bigfix-skill

An [Agent Skill](https://agentskills.io) for authoring, reviewing, and validating HCL BigFix
content: Relevance (client and session), ActionScript, and BES XML (Fixlets, Tasks, Analyses,
Baselines). It ships the BES.xsd schema, two validators, and worked examples.

## Layout

```text
SKILL.md                    entry point: workflow and the rules that matter most
reference/relevance.md      language reference with verified precedence and error-handling patterns
reference/regex.md          the three regex families, per-OS portability matrix, counting, version guards
reference/inspectors.md     copy-ready client and session relevance by domain
reference/actionscript.md   command reference and cross-platform patterns
reference/bes-xml.md        .bes structure, element order, MIME fields, validation, import
reference/common-gotchas.md real-world lessons: client paths, brace escaping, common mistakes
reference/scan-toolkit.md   __MitigationToolkit scan layout: run a scan from a Task, parse its output, read results in relevance
reference/bigfix-scanner.md BigFix Scanner cache (bf-scanner.db): sqlite database inspector, api_* views, worked queries with output
schemas/BES.xsd             schema from BES Console 11.0.7.61
scripts/validate_bes.py     schema validation + lint (Python 3.10+, deps in requirements.txt)
requirements.txt            lxml, the Python validator's only dependency
scripts/Validate-Bes.ps1    schema validation (PowerShell 7, no dependencies)
examples/*.bes              sample Fixlet, Task, and Analysis that validate against the schema,
                            including a complete scan content set: signature deployment,
                            three platform scan Tasks, a results Analysis, and a removal Task
examples/regex/             runnable Fixlet Debugger .qna files per regex family, with real
                            qna answers and the per-OS files for cases that diverge
skills/bigfix-console-authoring-skill/
                            sub-skill: Console Dashboards and Wizards (.ojo) - presentation
                            relevance, the console JavaScript API, BESOJO.xsd, a .ojo validator
```

## Use as a submodule

```bash
git submodule add https://github.com/Jwalker107/bigfix-skill.git .agents/skills/bigfix-skill
git submodule update --init
```

Then reference it from the parent repository's `AGENTS.md` (or `CLAUDE.md`) so agents load it for
BigFix work.

## Validate content

```bash
pip install -r .agents/skills/bigfix-skill/requirements.txt
python .agents/skills/bigfix-skill/scripts/validate_bes.py path/to/content.bes
python .agents/skills/bigfix-skill/scripts/validate_bes.py --strict .agents/skills/bigfix-skill/examples
```

```powershell
pwsh -File .agents/skills/bigfix-skill/scripts/Validate-Bes.ps1 path/to/content.bes
```

Exit code 0 means every file validated. Schema validation does not evaluate relevance or run
ActionScript; test those with qna, the Fixlet Debugger, or a lab endpoint.

## Updating the schema

Copy `BES.xsd` from a current console install (`%ProgramFiles(x86)%\BigFix Enterprise\BES Console\Reference\BES.xsd`)
into `schemas/` and update the version noted in `SKILL.md` and `reference/bes-xml.md`.
