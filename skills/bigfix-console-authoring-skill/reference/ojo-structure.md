# The `.ojo` File: Structure, UI Hooks and Pages

A `.ojo` is the XML wrapper around one or more HTML pages that the BigFix Console renders.
The element model below is `schemas/BESOJO.xsd` as shipped with Console 11.0.7.61.

## 1. Element model

```text
BES
└── Wizard
    ├── Charset?        normalizedString
    ├── Title?          normalizedString
    ├── DashboardID?    normalizedString
    ├── UIHooks?        (attributes only)
    ├── DefaultPage     string            REQUIRED
    └── Page+           (attributes: Name, Src, DocType)
        ├── Title?      normalizedString
        ├── Head?       string
        └── HTML        string            REQUIRED
```

The order is fixed and **the tag names are case sensitive**. `<DefaultPage>` is required and
must name one of the `Page` elements; a wizard whose `DefaultPage` does not match a `Page Name`
opens blank.

| Element | Purpose |
| --- | --- |
| `Charset` | Character set for the page bodies. Omit it and use UTF-8 in the XML declaration. |
| `Title` | Menu and nav bar label, and the default window title. A `Page`'s own `Title` overrides it while that page is shown. |
| `DashboardID` | Explicit id for the dashboard data store namespace. Normally omitted - the Console derives it from the file name, which is what `dashboard id of current wizard` returns. |
| `UIHooks` | Where the entry point appears and how it launches. See section 2. |
| `DefaultPage` | Name of the page shown first. |
| `Page` | One HTML document. See section 3. |

## 2. `UIHooks`

```xml
<UIHooks Menu="Dashboards/Overviews" NavBar="Dashboards"
         LaunchType="Document" RequiresAuthoring="false"></UIHooks>
```

| Attribute | Values | Notes |
| --- | --- | --- |
| `Menu` | menu path | Omit it and no menu item is created. `/` makes a sub-menu. An accelerator letter is written `&amp;` before the letter, so the built-in Wizards menu is `Wi&amp;zards`, never `Wizards` - an inconsistent accelerator creates a *second* menu. |
| `NavBar` | section name | Omit it and no nav bar link is created. A section that does not exist is created, alphabetically, at the top. |
| `LaunchType` | `Dialog` (default), `Document` | `Document` opens an MDI document window - use it for dashboards. `Dialog` opens a modal dialog - use it for step-by-step wizards. |
| `RequiresAuthoring` | `true` (default), `false` | `true` hides the entry point from operators without custom-content authoring rights. Dashboards that only read data should set `false`. |
| `PostEvans` | `true`, `false` | Set `true` to keep a `.ojo` with an empty `Menu` visible on Evans (8.0) and later. |

### Relevance-valued `Menu` and `NavBar`

If an attribute value begins with `(` and ends with `)`, it is evaluated as session relevance.
An expression that errors, returns nothing, or returns a plural is treated as the empty string,
which is the same as omitting the attribute. The wizard is still loaded into the wizard store
and can still be reached through `link of bes wizard`.

```xml
<UIHooks
  Menu='(if (exists bes site whose (name of it = "BES Support")) then "Dashboards" else "")'
  NavBar='(if (exists bes site whose (name of it = "BES Support")) then "Dashboards" else "")'
  LaunchType="Document" RequiresAuthoring="false"></UIHooks>
```

Use this to hide a dashboard whose supporting Fixlets, Tasks or Analyses are not present. A
dashboard that renders nothing because its content was globally hidden looks broken to a
non-master operator; hiding the entry point is better. Note that inside an XML attribute the
relevance string quotes must be escaped as `&quot;` when the attribute itself is double-quoted,
or use single quotes around the attribute as above.

## 3. `Page`

```xml
<Page Name="Main" DocType="HTML5">
  <Title>My Dashboard</Title>
  <Head><![CDATA[
    <meta http-equiv="X-UA-Compatible" content="IE=11">
    <link rel="stylesheet" href="commonblue.css" type="text/css" />
    <link rel="stylesheet" href="mydashboard.css" type="text/css" />
  ]]></Head>
  <HTML><![CDATA[
    <script language="javascript">InsertUtilityDiv();</script>
    ...
  ]]></HTML>
</Page>
```

| Attribute | Notes |
| --- | --- |
| `Name` | The page's identifier, used by `DefaultPage` and `linkpage:`. |
| `DocType` | **Set it to `HTML5`.** Without it the Console emits a legacy doctype and IE picks a quirks or IE7 document mode. |
| `Src` | Loads the page body from a separate file in the same folder instead of from `<HTML>`. Useful for keeping a large page in a `.html` file your editor understands. |

### `DocType` and `X-UA-Compatible` together

`DocType="HTML5"` gives the document an HTML5 doctype; the meta tag tells the embedded IE host
to use its newest engine rather than a compatibility mode. **Both are needed.** Put the meta
first in `<Head>`, before any other tag or script - IE ignores it if content precedes it.

```html
<meta http-equiv="X-UA-Compatible" content="IE=11">
```

Verify at runtime with `document.documentMode`; it should be 11. Anything lower means one of
the two is missing or the Console build predates HTML5 page support.

### `Head` vs `HTML`

`Head` goes inside the generated `<head>`; `HTML` becomes the `<body>`. Stylesheets, the
compatibility meta, and an early `window.onerror` handler belong in `Head` so they are in force
before the body runs. Everything else goes in `HTML`.

## 4. CDATA, and CDATA inside CDATA

The page body is XML character data, so wrap it in `<![CDATA[ ... ]]>` and the body may then
contain `<` and `>` freely. The one sequence that must never appear literally inside it is the
CDATA terminator `]]>`.

That matters when a Wizard builds `.bes` XML for import, because `.bes` descriptions are
themselves CDATA. Two ways out:

**Build the inner CDATA in JavaScript** (preferred - it keeps the file readable):

```javascript
var desc = "<Description><!" + "[CDATA[" + html + "]]" + "></Description>";
```

**Or close and reopen the outer CDATA around it** (the classic form, from the wiki):

```xml
<HTML><![CDATA[
  ... page html ...
  <xml id="theXML">
    <BES><Analysis><Title>x</Title><Description>
    ]]>
    &lt;![CDATA[
    <![CDATA[
      ... description html ...
    ]]>
    ]]&gt;
    <![CDATA[
    </Description></Analysis></BES>
  </xml>
]]></HTML>
```

## 5. Navigation between pages

A multi-page wizard is **one HTML document**. Clicking Next does not reload the page; it moves
to another section of the same document. Consequences:

- A `<?relevance ?>` anywhere in any page is evaluated **once, at load**, before the user sees
  page 1. Anything that must reflect a choice the user made has to use `EvaluateRelevance()` or
  `Relevance()` at the time it is needed.
- Global JavaScript state survives navigation, because the script never unloads.

Navigate with the `linkpage:` protocol:

```javascript
window.location.href = "linkpage:FinalPage";
```

```html
<a href="linkpage:FinalPage">Continue</a>
```

### `TheDataStore`

An element with `id="TheDataStore"` has its contents preserved across `linkpage:` navigation,
and restored when the Console relaunches the wizard (for example when a user edits a Fixlet
that the wizard created). Put serialized state there, not in a global, if it has to survive a
relaunch.

```html
<div id="TheDataStore" style="display: none;"></div>
```

One exception: a `DIV` with `id="finishClicked"` is reset to `"0"` on relaunch.

## 6. Where the files live, and how to load one

A dashboard is a folder, not a single file: the `.ojo` plus its `.css`, `.js` and images.

**During development** use the Console's **Debug > Load Wizard**. Enable the Debug menu first:
press `Ctrl + Shift + Alt + D` and tick "Show Debug Menu", or set the DWORD
`HKCU\Software\BigFix\Enterprise Console\NoEditMenus\Show Debug Menu` to 1 and restart.

Point it at the `.ojo` **inside its folder** - the Console copies the whole folder, so a
stylesheet or image outside it will not be found. Close and reopen the document to pick up an
edit; the XML is re-read each time.

**For deployment** add the files to a custom site. The Console gathers them to every subscribed
operator.

### Files the Console already provides

In `%ProgramFiles(x86)%\BigFix Enterprise\BES Console\Reference\`:

| File | What it gives you |
| --- | --- |
| `wizards.js` | every console API function - read it when a signature is in doubt |
| `common.js` | `ToggleSectionVisibility()`, `ExpandAll()`, `CollapseAll()`, `ToggleVisibility(id)` |
| `commonblue.css` | the base stylesheet; list your own stylesheet *after* it to override |
| `BESOJO.xsd` | the schema in `schemas/` here |
| `QNAWizard.ojo`, `PresentationTest.ojo`, `FilterExample.ojo` | shipped worked examples |

Reference them by bare name - the Console resolves them from its own Reference folder:

```html
<link rel="stylesheet" href="commonblue.css" type="text/css" />
<link rel="stylesheet" href="mydashboard.css" type="text/css" />
<link rel="stylesheet" media="print" href="mydashboard_print.css" />
<script src="common.js"></script>
```

The print stylesheet goes last. The site directory of the running dashboard is
`document.getElementsByTagName('base')[0].href`.

## 7. Presentations in Fixlets, Tasks and Analyses

The same HTML, relevance PIs and JavaScript work inside a `<Description>` of a `.bes` object -
that is what "presentationfying" an Analysis means. Differences:

- There is no `.ojo` wrapper, no `UIHooks`, no pages and no `linkpage:`.
- `document.body.ontakeaction` is the hook for a take-action link; see
  `reference/javascript-api.md`.
- Ship the `.css`, `.js` and images in the **same site** as the object.
- Author in a real editor and paste in; the Console's source editor has no newlines and will
  mangle hand edits.
