# bigfix-console-authoring-skill

A sub-skill of [bigfix-skill](../../) for authoring, reviewing and validating **HCL BigFix
Console Dashboards and Wizards** - the `.ojo` files the Windows BigFix Console renders in its
embedded Internet Explorer host. Console Dashboards and Wizards do not render in WebUI or BFUI.

The parent skill owns Relevance, ActionScript and `.bes` XML. This one owns the presentation
layer: the `.ojo` element model, presentation relevance, the console JavaScript API, and the
IE11 rendering host.

## Layout

```text
SKILL.md                            entry point: when to use it, workflow, the rules that matter
reference/ojo-structure.md          .ojo element model, UIHooks, pages, DocType/Head, CDATA, linkpage:, deployment
reference/presentation-relevance.md <?relevance ?> vs EvaluateRelevance vs Relevance, the html type,
                                    refresh blocks and signals, link inspectors, dashboard variables
reference/javascript-api.md         every console function with the signature read from wizards.js 11.0.7.61
reference/gotchas.md                the traps that produce no error message, with a pre-handover checklist
schemas/BESOJO.xsd                  the .ojo schema from BES Console 11.0.7.61
scripts/validate_ojo.py             schema validation plus the lint rules (Python 3.10+, needs lxml)
requirements.txt                    lxml, the validator's only dependency
examples/dashboard-starter.ojo      a minimal schema-valid Dashboard: HTML5 doctype, error capture,
                                    log panel, both relevance APIs, a refresh handler
```

## Validate content

```bash
pip install -r requirements.txt
python scripts/validate_ojo.py path/to/dashboard.ojo
python scripts/validate_ojo.py --strict examples
```

Exit code 0 means every file passed. `--strict` fails on warnings too.

The validator checks the file against `BESOJO.xsd` and then lints for the failures that the
Console reports as a blank window rather than an error: a missing `DocType="HTML5"` or
`X-UA-Compatible` meta, a `DefaultPage` that names no page, ES6 syntax, element ids and
function names that collide with the ones the Console injects, a literal `</script>` inside a
JavaScript string, unpaired or unthrottled refresh blocks, and `OpenComputerGroup` called with
a string-built array.

Schema validation does not evaluate relevance or run JavaScript. Load the file in a real
Console with **Debug > Load Wizard** before claiming it works.

## Sources

Reference material is adapted from the BigFix internal wiki pages *Wizard Authoring Notes*,
*Presentation Authoring Notes*, *Content:6.0 Content Creation Documentation*,
*Content: External Programs in Wizards/Dashboards*, *Grinnell Dashboard APIs* and *All Available
JavaScript Console Hooks*, and from
[jgstew/bigfix-content `dashboards`](https://github.com/jgstew/bigfix-content/tree/main/dashboards)
- in particular `DashboardFeatureTester.ojo`, which is the source of the modern
`DocType="HTML5"` + `X-UA-Compatible` pattern and of several of the behavioural notes in
`reference/gotchas.md`.

Those wiki pages are accurate but old, and describe behaviour by release code name (PostEvans,
Grinnell, Davis). This skill targets current releases only: where a page describes a feature as
new in some release, it is treated as simply present. Every JavaScript signature was re-read
from `wizards.js` of an installed Console 11.0.7.61 rather than trusted from the wiki, and the
differences are called out in `reference/javascript-api.md`.
