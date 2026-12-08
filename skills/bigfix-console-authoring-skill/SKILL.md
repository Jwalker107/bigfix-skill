---
name: bigfix-console-authoring-skill
description: Author, review, debug, and validate HCL BigFix Console Dashboards and Wizards - .ojo files, presentation relevance processing instructions, the console JavaScript API (EvaluateRelevance, Relevance, ImportXML, TakeFixletAction, scratch file operations, dashboard variables), UIHooks, and the IE11 rendering host. Use whenever a request mentions a Console Dashboard or Wizard, a .ojo file, presentation relevance, <?relevance ?>, EvaluateRelevance, wizards.js, UIHooks, DefaultPage, linkpage:, TheDataStore, dashboard variables, or a presentationfied Analysis or Fixlet description. Invoked by bigfix-skill for Console presentation work.
license: MIT
metadata:
  version: "1.0.0"
  schema: BESOJO.xsd from BES Console 11.0.7.61
  verified: The JavaScript API signatures in reference/javascript-api.md were read from Reference/wizards.js of an installed BES Console 11.0.7.61 on 2026-12-08, and the element model from that install's Reference/BESOJO.xsd. Behavioural notes credited to DashboardFeatureTester.ojo were observed by its author on an 11.x console and are not reproduced here. No dashboard in this skill was loaded into a live Console during authoring
---

# BigFix Console Dashboard and Wizard Authoring

Dashboards and Wizards are HTML documents that the **Windows BigFix Console** renders in an
embedded Internet Explorer host. They are not WebUI or BFUI content and do not render there.
A Dashboard and a Wizard are the same file format - a `.ojo` - and differ only in `LaunchType`
and in how many pages they use.

Read `reference/ojo-structure.md` before writing a file, `reference/gotchas.md` before debugging
one. The other two references are lookup tables, not prose: open the entry you need.

## Decide what you are building

| You want | Build | `LaunchType` | Pages |
| --- | --- | --- | --- |
| A view of deployment data, opened from the nav bar | Dashboard | `Document` | one |
| A multi-step flow that collects input and creates content | Wizard | `Dialog` | several, linked with `linkpage:` |
| A view embedded in a Fixlet, Task or Analysis | presentation | n/a - it is the `<Description>` body | one |

All three use the same presentation relevance and the same JavaScript API. A Wizard launched
with `LaunchType="Document"` is just a Dashboard with more than one page.

## Workflow

1. **Start from the skeleton** in `reference/ojo-structure.md`, or copy
   `examples/dashboard-starter.ojo`. Always `DocType="HTML5"` on every `<Page>` and
   `<meta http-equiv="X-UA-Compatible" content="IE=11">` as the first thing in `<Head>` - without
   both, the Console renders in a legacy document mode and modern CSS and DOM calls fail.
2. **Call `InsertUtilityDiv()`** as the first script in `<HTML>`. Several API functions do
   nothing until the utility div exists.
3. **Include the log panel.** There is no browser console in the Console host, so a dashboard
   with no logging is undebuggable on a customer's machine. The starter example ships a
   `bfLog()` panel; keep it, and log every API call and every caught exception through it.
4. **Choose how relevance is evaluated.** `<?relevance ?>` runs once at page load;
   `EvaluateRelevance()` and `Relevance()` run when you call them. A multi-page Wizard loads
   once, so a `<?relevance ?>` on page 3 is evaluated before the user ever sees page 1. Details
   in `reference/presentation-relevance.md`.
5. **Wrap every relevance call in try/catch.** An error in session relevance throws; an
   unhandled throw leaves the dashboard half-rendered with no message.
6. **Write ES5 only.** No `let`, `const`, arrow functions, template literals, `Promise`,
   `Array.prototype.find` or `JSON` convenience beyond `JSON.parse`/`stringify`. The host is
   the IE11 engine.
7. **Validate** before handing anything over:
   - `python scripts/validate_ojo.py <file.ojo>` - schema check against `schemas/BESOJO.xsd`
     plus the lint rules in `reference/gotchas.md`.
   - Load it in a Console with **Debug > Load Wizard** pointed at the containing folder.
8. **Report** what was schema-validated, what was loaded in a real Console, and what was not.
   Schema validity says nothing about whether the relevance or the JavaScript works.

## The skeleton

```xml
<?xml version="1.0" encoding="UTF-8"?>
<BES>
  <Wizard>
    <Title>Custom - My Dashboard</Title>
    <UIHooks Menu="Dashboards" NavBar="Dashboards" LaunchType="Document" RequiresAuthoring="false"></UIHooks>
    <DefaultPage>Main</DefaultPage>
    <Page Name="Main" DocType="HTML5">
      <Title>My Dashboard</Title>
      <Head><![CDATA[
        <meta http-equiv="X-UA-Compatible" content="IE=11">
      ]]></Head>
      <HTML><![CDATA[
        <script language="javascript">InsertUtilityDiv();</script>
        <div id="TheDataStore" style="display: none;"></div>
        ...
      ]]></HTML>
    </Page>
  </Wizard>
</BES>
```

Element order is fixed by the schema: `Charset?`, `Title?`, `DashboardID?`, `UIHooks?`,
`DefaultPage`, then one or more `Page`. Inside a `Page`: `Title?`, `Head?`, `HTML`.
`DefaultPage` is **required** and must name a `Page`. The tags are case sensitive.

## Rules that matter

- **`DocType="HTML5"` plus the `X-UA-Compatible` meta, on every page.** This is the single
  highest-value line in the file. Omit it and `document.documentMode` drops to 5 or 7, where
  `getElementById` on a name, `addEventListener`, and most CSS layout behave differently.
- **A processing instruction is replaced everywhere in the page, including inside JavaScript
  string literals.** To write a PI as text, split it: `"<" + "?Relevance ... ?" + ">"`.
- **The page body lives in CDATA**, so the sequence `]]>` must never appear literally. Generated
  XML that needs its own CDATA closes it as `']]' + '>'`.
- **A literal `</script>` inside a JS string ends the script block.** Split it the same way.
- **Do not reuse a predefined element id.** The Console injects `TheUtilityScripts`,
  `BrowseData`, `ScratchFileOpsData`, `theScratchFileResult` and about twenty more; the full
  list is in `reference/gotchas.md`. A collision silently breaks the API that owns that id.
- **Console API functions live on `window` or on `window.external`**, and which one varies by
  function and version. Probe both, and treat `typeof` returning `"unknown"` as present - IE
  reports host objects that way.
- **Never build a computer-id list into an HTML string.** `OpenComputerGroup(myArray)`, never
  `OpenComputerGroup(new Array(` + ids + `))` - the string form raises "Out of Memory" on a
  large deployment.
- **`EvaluateRelevance` returns strings; `Relevance` returns native types.** Prefer `Relevance`
  for anything numeric or tuple-shaped, and its callback form for anything slow.
- **Dashboard variables are namespaced per dashboard** and are either private (per operator) or
  shared (per deployment). Writing a shared variable from Web Reports as a non-admin fails.

## Files in this skill

| Path | Use it for |
| --- | --- |
| `reference/ojo-structure.md` | the `.ojo` element model, `UIHooks`, pages, `DocType`/`Head`, CDATA nesting, `linkpage:`, `TheDataStore`, where files live and how to load one |
| `reference/presentation-relevance.md` | `<?relevance ?>` vs `EvaluateRelevance` vs `Relevance`, the `html` type and tag inspectors, refresh blocks and signals, link inspectors, dashboard variables and their session inspectors |
| `reference/javascript-api.md` | every console function with the signature read from `wizards.js` 11.0.7.61, grouped by purpose, with the sync and async forms marked |
| `reference/gotchas.md` | the traps that cost hours: PI replacement in script, CDATA, IE11, predefined ids, `MoveFile`, `LoadPresentation`, refresh storms |
| `schemas/BESOJO.xsd` | the `.ojo` schema from Console 11.0.7.61 |
| `scripts/validate_ojo.py` | schema validation plus the lint rules (needs `lxml`) |
| `examples/dashboard-starter.ojo` | a minimal, schema-valid Dashboard with the log panel, error capture, a refresh handler and both relevance APIs wired up |

## Relationship to bigfix-skill

The parent `bigfix-skill` owns Relevance, ActionScript and `.bes` XML. This skill owns the
presentation layer. When a Dashboard creates content, the `.bes` XML it imports is the parent
skill's territory - write it there, validate it with `validate_bes.py`, then embed it.

## When you cannot verify

Say so. Schema validation proves the `.ojo` parses and its elements are in order. It does not
prove the relevance resolves, the JavaScript runs under IE11, or the dashboard renders. If you
had no Windows Console to load the file into, label it "schema-validated, not Console-tested"
and name the API calls and inspectors that most need a real run.
