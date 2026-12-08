# Console Dashboard Gotchas

The failures below are the ones that cost hours, because almost none of them produces a useful
error message. Several were recorded by the author of `DashboardFeatureTester.ojo` while
writing that file against an 11.x Console.

## 1. The Console replaces processing instructions *everywhere*

PI substitution runs over the whole page text before the browser ever sees it - including
inside `<script>` blocks and inside JavaScript string literals. This is occasionally useful:

```javascript
var dashId = "<?Relevance dashboard id of current wizard ?>";   // evaluated at load
```

and it is a trap whenever you want the characters themselves. To write a PI as *text*, split
it so the opener never appears whole:

```javascript
var sample = "<" + "?Relevance now ?" + ">";
```

The same applies to any regex that matches PIs, and to any string you build for
`LoadPresentation` output.

## 2. The CDATA terminator

The page body is inside `<![CDATA[ ... ]]>`, so the three characters `]]>` must never appear
literally in it. When generating XML that needs its own CDATA section:

```javascript
var desc = "<Description><!" + "[CDATA[" + body + "]]" + "></Description>";
```

The alternative - closing and reopening the outer CDATA around an escaped inner one - is in
`ojo-structure.md` section 4.

## 3. A literal `</script>` inside a JS string ends the script block

The HTML parser looks for the closing tag without parsing JavaScript, so this truncates your
script:

```javascript
var bad = "<script src='x.js'></script>";     // breaks the page
var ok  = "<script src='x.js'><" + "/script>";
```

Likewise, a literal `<!--` inside a script block can change where the browser thinks the script
ends. Build it as `"<" + "!-" + "-"` if you need it.

## 4. The engine is IE11 - write ES5

The Console renders dashboards in an embedded Internet Explorer host. **No** `let`, `const`,
arrow functions, template literals, `Promise`, `class`, `Object.assign`, `Array.find`,
`Array.includes`, `String.includes`, default parameters, destructuring or spread. `JSON.parse`
and `JSON.stringify` are available; most other modern library methods are not.

Confirm the mode at runtime:

```javascript
if (document.documentMode !== 11) {
    bfLog("WARN", "documentMode is " + document.documentMode + " - check DocType and X-UA-Compatible");
}
```

A `documentMode` below 11 almost always means `DocType="HTML5"` is missing from the `<Page>`
tag, or `<meta http-equiv="X-UA-Compatible" content="IE=11">` is missing or is not the first
thing in `<Head>`.

## 5. There is no browser console

`console.log` may not exist, and when it does there is no developer tools window to read it in.
**A dashboard with no logging cannot be debugged on a customer's machine.** Build in a log
panel - a `<textarea>` fixed to the bottom of the page - and route everything through it:
API calls, caught exceptions, relevance that returned nothing. `examples/dashboard-starter.ojo`
has a minimal one. Give the operator a "Copy log" button so they can paste it back to you.

Install an error trap in `<Head>`, before anything else runs, so errors thrown during load are
captured too:

```javascript
window.onerror = function (msg, src, line, col) {
    // wizards.js reports harmless errors at 0:0 on IE11; swallow those
    if (src && src.toString().indexOf("/wizards.js") !== -1 && line === 0 && col === 0) { return true; }
    bfLog("JSERR", msg + " @ " + src + ":" + line + ":" + col);
    return false;
};
```

That `wizards.js` 0:0 suppression is deliberate: the Console's own script raises errors there
on IE11 that do not indicate a problem with your page. Count them rather than hiding them
entirely.

## 6. Predefined element ids

The Console injects a hidden utility div whose children carry fixed ids, and the file, browse,
refresh and action APIs read and write them. **Reusing one of these ids silently breaks the API
that owns it** - no error, the call just does nothing or returns the wrong value.

```text
TheUtilityScripts        TheDataStore              finishClicked
BrowseData               ButtonBrowse              theBrowseExtension
theBrowseFilters         theBrowseForFolderFlag    theBrowseInitialPath
theBrowseFileMustExistFlag                         theBrowsePathMustExistFlag
theBrowseNoValidateFlag  theBrowseHideReadOnlyFlag theBrowseOverwritePromptFlag
theBrowseCreatePromptFlag                          theBrowseNoReadOnlyReturnFlag
theBrowseNoTestFileCreateFlag                      theBrowseAllowMultiSelectFlag
theBrowseResultCancelFlag                          theBrowseResultFullPath
LoadPresentationData     ButtonLoadPresentation    thePresentationPath
thePresentationResult    RegisterRefreshHandlerData
ButtonRegisterRefreshHandler                       theRegisterRefreshElementID
theRegisterRefreshSignalName                       ScratchFileOpsData
ButtonScratchFileOps     theScratchFileOperation   theScratchFileInputPath
theScratchFileOutputPath theScratchFileRecurseFlag theScratchFileResult
StopActionData           ButtonStopAction          theStopActionIDList
theStopActionSuccessFlag theSuppressWarningsFlag   ActivateAnalysisData
ButtonActivateAnalysis   theActivateAnalysisIDList theActivateAnalysisDeactivateFlag
theActivateAnalysisReactivateFlag                  theActivateAnalysisSuccessFlag
ConnectionInfoData       GetConnectionInfo         theConnectionInfoCurrentDSN
theConnectionInfoCurrentUser
```

Function names collide the same way: do not define a global function with the name of any
console API (`ImportXML`, `WriteFile`, `Relevance`, ...). Prefix your own with something
short - `bf`, or the dashboard's initials.

`TheDataStore` and `finishClicked` are the two you are *meant* to define; see
`ojo-structure.md` section 5.

## 7. `getElementById` can find the wrong element

`thePresentationResult` and friends are real elements in the page. If you put HTML returned
from `LoadPresentation` into your own div, a `getElementById` for an id inside it may find the
Console's hidden copy instead of yours. Clear the Console's copy first, and search within your
own container rather than the document:

```javascript
function bfChildText(container, id) {
    var all = container.getElementsByTagName("*");
    for (var i = 0; i < all.length; i++) { if (all[i].id === id) { return all[i].innerText; } }
    return "";
}
```

## 8. `MoveFile` may not move anything

`MoveFile(scratchPathSrc, scratchPathDest, allowOverwriteFlag)` has been observed returning
`"Success"` on 11.x without removing the source. Verify it on your Console version, and fall
back to copy-then-delete, which is reliable:

```javascript
function bfMoveFile(scratchSrc, scratchDest, allowOverwrite) {
    var r = CopyFile(bfScratch(scratchSrc), scratchDest, allowOverwrite);   // CopyFile takes a FULL source path
    if (r !== "Success") { return r; }
    return DeleteFile(scratchSrc);
}
```

Note the asymmetry that causes most scratch-file bugs: `CopyFile`, `CopyFolder`, `MakeArchive`,
`GetFileSHA1` and `GetFileSize` take a **full** source path, while `MoveFile`, `WriteFile`,
`DeleteFile`, `DeleteFolder`, `DeleteTree` and `MakeFolder` take a **scratch sub-path**.

## 9. `LoadPresentation` may not evaluate PIs

On 11.x, `LoadPresentation(path)` has been observed returning the file contents with the
`<?relevance ?>` instructions untouched. Also, once an unevaluated PI has been through
`innerHTML`, IE serializes it back as an HTML **comment**, so a fallback has to match both
forms:

```javascript
var BF_COMMENT_OPEN = "<" + "!-" + "-";
var BF_PI = new RegExp("(?:<\\?|" + BF_COMMENT_OPEN + "\\?)relevance\\s+([\\s\\S]*?)\\?(?:-" + "->|>)", "gi");

function bfRenderPIs(html) {
    return String(html).replace(BF_PI, function (all, expr) {
        try {
            var r = EvaluateRelevance(expr);
            return bfEsc(typeof r === "string" ? r : [].slice.call(r || []).join(""));
        } catch (e) {
            return bfEsc("[error: " + (e.description || e.message || e) + "]");
        }
    });
}
```

This always escapes the result, because it cannot tell an `html`-typed result from a `string`
one the way the Console can.

## 10. `OpenComputerGroup` and "Out of Memory"

Building a computer-id list into an HTML string blows up on a real deployment:

```javascript
// WRONG - throws "Out of Memory" with tens of thousands of ids
link.innerHTML = '<span onclick="OpenComputerGroup(new Array(' + ids + '))">' + ids.length + '</span>';

// RIGHT - keep the array in a variable and pass the reference
link.innerHTML = '<span onclick="OpenComputerGroup(myIds)">' + ids.length + '</span>';
```

## 11. Relevance errors inside `whose` vanish; relevance errors in a PI kill the page

A session relevance error in a `<?relevance ?>` PI fails that instruction. In
`EvaluateRelevance` it throws, and an unhandled throw stops the rest of your initialization -
the dashboard renders half-built with no message. Wrap every call:

```javascript
function bfEval(rel, fallback) {
    try { return EvaluateRelevance(rel); }
    catch (e) { bfLog("ERROR", rel + " -> " + (e.description || e.message || e)); return fallback; }
}
```

Keep relevance calls together in a few named functions rather than scattered through the page,
so a failure is localized and retryable.

## 12. `RegisterRelevance` fires immediately with `false`

On 11.x the callback runs once right after registration, with the expression's current value.
Check the value; do not treat "callback ran" as "condition met". The only way to unregister is
to re-register the same id with the expression `"false"`.

## 13. Refresh storms

A `<?BeginRefreshRelevance?>` with no attributes refreshes on **every** console signal with no
minimum interval. On a large deployment `ActionResults` and `PropertyResults` fire constantly,
and a block that re-runs an expensive session query each time will make the Console unusable.
Always name the signals you depend on and give each a minimum interval:

```xml
<?BeginRefreshRelevance id="Counts" ActionResults="00:01:00" Computers="00:05:00" ?>
```

The 6.0-era guidance was that `RegisterRefreshHandler` is avoided in shipped dashboards for
exactly this reason. If you use it, debounce in JavaScript.

## 14. The refresh `<span>` changes your layout

`<?BeginRefreshRelevance?>` becomes a `<span>` and `<?EndRefreshRelevance?>` a `</span>`. An
inline element now wraps whatever is between them, so a block-level layout inside a refresh
block may render differently than the same markup outside one. Put the block boundary where a
span is harmless, or style it `display: block`.

Two more consequences: the default id is `__DRRSN`, so an unnamed block can appear only once;
and a button calling `ManualRefresh("X")` must live **outside** block `X`, or the refresh
replaces the script that is running.

## 15. XML tag names are case sensitive

`<page>`, `<html>`, `<uihooks>` and `<defaultpage>` are all wrong. The schema will reject them,
but the Console's own failure mode is a blank window.

## 16. `typeof` on a host method returns `"unknown"`

Already covered in `javascript-api.md` section 0, repeated here because it is the single most
common cause of "the API is missing" reports that are not: test `!== "undefined"`, never
`=== "function"`, and wrap each probe in its own `try`.

## 17. Timers run late on a busy Console

`setTimeout` callbacks have been seen running many seconds late - over twelve in one case -
while the Console is gathering or refreshing. Never use a short timeout as a correctness
mechanism. If you must wait for something, measure the actual elapsed time rather than assuming
the timer fired on schedule, and set generous give-up windows.

## 18. Lint checklist before handing a dashboard over

- [ ] `DocType="HTML5"` on **every** `<Page>`
- [ ] `<meta http-equiv="X-UA-Compatible" content="IE=11">` first in **every** `<Head>`
- [ ] `InsertUtilityDiv()` is the first script in `<HTML>`
- [ ] `DefaultPage` names a real `Page`
- [ ] No literal `]]>`, `</script>` or `<?relevance` inside a JavaScript string
- [ ] No ES6 syntax
- [ ] No element id or function name from the predefined list in section 6
- [ ] Every `EvaluateRelevance` / `Relevance` call is inside `try/catch`
- [ ] Refresh blocks name their signals and set intervals
- [ ] A log panel exists and errors reach it
- [ ] `python scripts/validate_ojo.py` passes
- [ ] Loaded once in a real Console via Debug > Load Wizard
