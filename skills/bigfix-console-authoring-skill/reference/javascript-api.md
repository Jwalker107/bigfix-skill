# The Console JavaScript API

Every signature in the tables below was read from
`%ProgramFiles(x86)%\BigFix Enterprise\BES Console\Reference\wizards.js` of an installed
**BES Console 11.0.7.61** on 2026-12-08. Where that disagrees with the published wiki notes the
file wins, and the difference is called out.

`wizards.js` is plain, readable JavaScript. When a signature is in doubt on a given Console
version, read that Console's copy - it is the only authority that matches what is running.

## 0. Calling convention

### `window` or `window.external`

Some functions are globals defined by `wizards.js`; some are host methods on `window.external`;
some are both, and which is which has varied across versions. Probe both:

```javascript
function bfWhere(name) {
    try { if (typeof window[name] !== "undefined") { return "window"; } } catch (e) {}
    try { if (window.external && typeof window.external[name] !== "undefined") { return "external"; } } catch (e) {}
    return "";
}
```

Two IE quirks make the naive version wrong:

- **`typeof` on a host method can return `"unknown"`**, not `"function"`. Test for
  `!== "undefined"`, never for `=== "function"`.
- **Reading an absent member of `window.external` can throw**, so each probe needs its own
  `try`.

### `.apply` does not work on host methods

`window.external.Foo.apply(...)` fails in IE. Dispatch on argument count:

```javascript
function bfCall(name, args) {
    var where = bfWhere(name);
    if (!where) { throw new Error(name + " is not available in this context"); }
    var o = (where === "window") ? window : window.external;
    var a = args || [];
    switch (a.length) {
        case 0: return o[name]();
        case 1: return o[name](a[0]);
        case 2: return o[name](a[0], a[1]);
        case 3: return o[name](a[0], a[1], a[2]);
        case 4: return o[name](a[0], a[1], a[2], a[3]);
        case 5: return o[name](a[0], a[1], a[2], a[3], a[4]);
        case 6: return o[name](a[0], a[1], a[2], a[3], a[4], a[5]);
        default: return o[name](a[0], a[1], a[2], a[3], a[4], a[5], a[6]);
    }
}
```

### The async callback object

Every asynchronous API takes the same shape as its last argument. Supply it and the call runs
in the background; omit it and the call is synchronous.

```javascript
{
    success: function (result) { /* ... */ },
    failure: function (error)  { /* error.error is the message, or error is a string */ }
}
```

### `InsertUtilityDiv()`

```html
<script language="javascript">InsertUtilityDiv();</script>
```

Call it as the **first script in `<HTML>`**. It injects the hidden `TheUtilityScripts` div
containing the element ids that the file, browse, refresh, stop-action and analysis-activation
APIs communicate through. Those APIs do nothing useful before it has run.

## 1. Relevance

| Function | Notes |
| --- | --- |
| `EvaluateRelevance(expr)` | Synchronous. String, or array of strings for a plural. Throws on error. Works in Web Reports. |
| `Relevance(expr)` | Synchronous. Native JS types; tuples preserved; plural is a special array (see `presentation-relevance.md`). |
| `Relevance(expr, callback)` | Asynchronous. |
| `RegisterRelevance(expr, callback, id)` | Fires `callback.success` when the dashboard data store changes and `expr` is true. Unregister by re-registering `id` with `"false"`. |
| `ColorizeRelevance(relevance, indent)` | Returns syntax-highlighted HTML for a relevance string. Undocumented but present in 11.x; useful for relevance-authoring dashboards. |

## 2. Refresh

| Function | Notes |
| --- | --- |
| `RegisterRefreshHandler(elementID, signalName)` | Fires `onclick` on the element when the signal arrives. `""` means any signal. Signal name lands in `theRegisterRefreshSignalName.innerText`. |
| `ManualRefresh(sectionName)` | Refreshes one `<?BeginRefreshRelevance?>` block. `""` or no argument targets the unnamed block. |
| `ManualRefreshAll()` | Refreshes every block. |

## 3. Dashboard variables

| Function | Notes |
| --- | --- |
| `StoreVariable(dashboardID, name, value, isPrivate)` | `isPrivate` defaults to `false` (shared). |
| `StorePrivateVariable(dashboardID, name, value)` | |
| `StoreSharedVariable(dashboardID, name, value)` | In Web Reports takes `(..., callback, databaseId)`. |
| `DeleteVariable(dashboardID, name, isPrivate)` | |
| `DeletePrivateVariable(dashboardID, name)` | |
| `DeleteSharedVariable(dashboardID, name)` | In Web Reports takes `(..., callback, databaseId)`. |

Read them back with the session inspectors in `presentation-relevance.md` section 6.

## 4. Creating and changing content

| Function | Notes |
| --- | --- |
| `ImportXML(xml, openDocuments, siteName, computerIDs)` | **The 11.x signature takes four arguments**, not the two the older wiki shows. Returns an array of created object ids, `undefined` if the user cancelled, and throws on invalid XML. `openDocuments` defaults to true. `siteName` `undefined` means the operator site. `computerIDs` restricts the Take Action dialog's targeting by computer id. |
| `ImportXMLToSite(xml, siteName, openDocuments)` | Note the argument order differs from `ImportXML`. |
| `EditFixlet(fixletID, xml)` | Edits a Fixlet, Task, Analysis, Baseline or computer group. Throws `UserCancelled` if the operator cancels the password prompt - unlike `ImportXML`. |
| `DeleteFixlet(fixletID)` / `DeleteFixlets(fixletIDs)` | |
| `DeleteProperty(propertyID)` / `DeleteProperties(propertyIDs)` | Master operators only. |
| `CreateCustomSite(siteName)` | Master operators only. Name: no `"` or newline, must not end in a space, 32 bytes or fewer. Check the operator is a master before calling. |
| `SyncBaseline(baselineID)` | Present in 11.x; undocumented in the wiki notes. |

### Building the XML

Define it as an XML data island in the page body - it must be in the CDATA, **not** inside a
`<script>` block - then edit it through the DOM:

```html
<xml id="theTaskXML">
  <BES xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="BES.xsd">
    <Task><Title></Title><Relevance>true</Relevance></Task>
  </BES>
</xml>
```

```javascript
var doc = theTaskXML.XMLDocument;
doc.selectSingleNode("BES/Task/Title").text = "My Task";
try {
    var ids = ImportXML(doc.xml, false);
    if (!ids) { bfLog("INFO", "import cancelled"); }
} catch (e) {
    bfLog("ERROR", "import failed: " + (e.description || e.message || e));
}
```

Set `SkipUI` to create an action without showing the Take Action dialog:

```javascript
doc.selectSingleNode("/BES").setAttribute("SkipUI", "true");
```

A Dialog wizard closes itself after a successful import with `ButtonCancel.click()`.

The `.bes` XML itself belongs to the parent `bigfix-skill` - author and validate it there.

## 5. Taking actions

| Function | Notes |
| --- | --- |
| `TakeFixletAction(id, siteID, contentID, parameters, callback)` | Opens the Take Action dialog non-modally, as if the operator clicked the action link. `parameters` is an object of action-parameter name/value pairs; the operator is prompted for any the script uses and the object omits. `callback(actionID)` runs after creation, and is **not** called if the operator cancels. |
| `TakeSecureFixletAction(id, siteID, contentID, parameters, secureParameters, callback)` | `secureParameters` are encrypted to the targeted agents. Using them forces static targeting and mailbox delivery. |
| `TakeFixletActionOnComputers(id, siteID, contentID, parameters, computerIDs, callback)` | Limits the dialog to the given computers **that are also relevant** to the fixlet. |
| `TakeSecureFixletActionOnComputers(id, siteID, contentID, parameters, secureParameters, computerIDs, callback)` | |
| `StopAction(actionID, options)` / `StopActions(actionIDArray, options)` | 11.x adds the `options` argument the older wiki does not show. |
| `MakeIDListFromArray(idArray)` | Comma-separated string from an array. |

`siteID` for custom content is the action site id, which exceeds the largest signed integer, so
pass it carefully:

```javascript
TakeFixletAction( Relevance("id of current fixlet"),
                  Relevance("id of current bes site"),
                  "Action1",
                  { Parameter1: "Value1" },
                  function (id) { bfLog("OK", "action " + id); } );
```

### `document.body.ontakeaction`

In a Fixlet or Task presentation, intercept the operator clicking a take-action link:

```javascript
document.body.ontakeaction = function (event) {
    if (event.contentID !== "Action1") { return true; }     // let the Console handle others
    TakeFixletAction( Relevance("id of current fixlet"),
                      Relevance("id of current bes site"),
                      "Action1", gatherFormValues() );
    return false;                                            // suppress the default
};
```

Return `false` (or set `event.resultValue = false`) to bypass normal processing.

## 6. Analysis activation

| Function |
| --- |
| `ActivateAnalysis(analysisID)` / `ActivateAnalyses(analysisIDArray)` |
| `DeactivateAnalysis(analysisID)` / `DeactivateAnalyses(analysisIDArray)` |
| `ReactivateAnalysis(analysisID)` / `ReactivateAnalyses(analysisIDArray)` |
| `BESFixletID(sid, fid)` - construct an id |
| `BESFixletIDToString()` |

Ids are `siteid:analysisid`. Non-master operator sites and custom sites have no id of their
own - use the master operator site id for analyses in them:

```text
((if (exists id of site of it) then id of site of it as string
  else id of all bes sites whose (master site flag of it) as string) & ":" & id of it as string) of
fixlets whose (not exists best activation of it or not active flag of best activation of it) of all bes sites
```

## 7. Scratch file operations

Write access is confined to a per-document temporary "scratch" folder, created when the
dashboard opens and **deleted when its window closes**. Most of these return the string
`"Success"` or a diagnostic message.

| Function | Path arguments |
| --- | --- |
| `GetScratchRootPath()` | returns the scratch root |
| `MakeFolder(scratchPath)` | scratch sub-path |
| `WriteFile(text, scratchPath, appendFlag)` | scratch sub-path. With `appendFlag` true the file must already exist. |
| `CopyFile(inputPath, scratchPath, allowOverwriteFlag)` | **full** source path, scratch destination |
| `CopyFolder(inputPath, scratchPath, recurseFlag)` | full source, scratch destination; destination must exist; an existing file or sub-folder is an error |
| `MoveFile(scratchPathSrc, scratchPathDest, allowOverwriteFlag)` | both scratch - see the caveat in `gotchas.md` |
| `DeleteFile(scratchPath)` | |
| `DeleteAllFiles(scratchPath, recurseFlag)` | deletes files, **not** folders |
| `DeleteFolder(scratchPath)` | must be empty |
| `DeleteTree(scratchPath)` | folder and all contents |
| `MakeArchive(inputPath, scratchPath, recurseFlag)` | full source path, scratch destination; creates a BES archive |
| `GetFileSHA1(inputPath)` | full path; returns the hash |
| `GetFileSize(inputPath)` | full path; returns a number, `-1` on error, with the message in `theScratchFileResult.innerHTML` |

To turn a scratch sub-path into a full path, prepend `GetScratchRootPath()`:

```javascript
function bfScratch(sub) {
    var root = GetScratchRootPath();
    var last = root.charAt(root.length - 1);
    return (last === "\\" || last === "/") ? root + sub : root + "\\" + sub;
}
```

## 8. Hashing, upload and download

| Function | Sync / async |
| --- | --- |
| `CalculateFileInfo(inputPath)` | sync; returns `{size, sha1, sha256}`, `null` on error |
| `CalculateFileInfo(inputPath, callback)` | async |
| `CompleteHashSet(hashAlgorithm, hashValue, callback)` | async; asks the server for the matching hash. `failure` gives `{errorCode, errorMessage}` - `1` invalid hash, `2` no mapped value, `-1` unknown |
| `UploadFile(inputPath)` | sync; returns the download URL, or a string beginning `"Error: "` |
| `UploadFile(inputPath, callback)` | async; `success` gives `{url, size, sha1, sha256}` |
| `UploadFileWithName(inputPath, outputPath, callback)` | 11.x; undocumented in the wiki notes |
| `DownloadFile(url, outputPath)` | sync; scratch sub-path |
| `DownloadFile(url, outputPath, callback)` | async; `outputPath` may be absolute; `success` gives `{path, size, sha1, sha256}` |
| `DownloadFileWithSHA1(url, outputPath)` | sync; returns the SHA1 |
| `ArchiveAndUploadFile(inputPath, outputPath, recurseFlag)` | sync; returns a **tab-delimited** `url \t size \t sha1` |
| `ArchiveAndUploadFile(inputPath, outputPath, recurseFlag, callback)` | async |
| `ArchiveAndUploadFile2(inputPath, outputPath, recurseFlag[, callback])` | returns a JSON object `{url, size, sha1, sha256}` - **prefer this** over the tab-delimited form |
| `ArchiveAndUploadFileEx(filePath, archiveName, recurseFlag, hashAlgorithm)` | 11.x; undocumented |
| `DownloadFileEx(url, filePath, hashAlgorithm)` / `UploadFileEx(filePath, hashAlgorithm)` | 11.x; undocumented |
| `AddFileToMailbox(computerID, filePath, fileName)` | delivers to `__BESData\mailboxsite\<fileName>`; overwrites |
| `AddFileToSite(siteNameStr, filePath, clientFile)` | empty `siteNameStr` means the master action site for a master operator, else the operator site. `clientFile` true sends it to agents |

Synchronous `UploadFile` and `DownloadFile` show a modal progress dialog the operator can
cancel. Prefer the callback forms in a dashboard - a sync upload freezes the whole Console.

## 9. Browse dialogs

| Function | Notes |
| --- | --- |
| `BrowseForFolder(initialPath)` | Returns the folder path, `""` if cancelled. **11.x accepts an initial path**, contrary to a 2007 wiki note that it always opens at My Computer. |
| `BrowseForFile(extension, filters, initialPath)` | Defaults `"*.*"` and `"All Files (*.*)\|\|"`. Filter form: `BES Files (*.bes)\|*.bes\|All Files (*.*)\|*.*\|\|` |
| `DoBrowseDialogWithFlags(extension, filters, forFolderFlag, initialPath, fileMustExistFlag, pathMustExistFlag, noValidateFlag, hideReadOnlyFlag, overwritePromptFlag, createPromptFlag, noReadOnlyReturnFlag, noTestFileCreateFlag, allowMultiSelectFlag)` | the full MFC `CFileDialog` surface |

## 10. Console UI

| Function | Notes |
| --- | --- |
| `OpenComputerGroup(cids, title)` | Ad-hoc computer group document from an array of ids (or one id). **Pass the array, never a string built into HTML** - see `gotchas.md`. |
| `OpenVisualization(xml)` | Opens the visualization view. |
| `OpenFindDialog(objectType, filterID)` | Returns the id of the filter the operator picks, edits or creates. Type is one of `Fixlet`, `Task`, `Baseline`, `Analysis`, `Computer Group Search`, `Computer`, `Action`, `User`, `Unmanaged Asset`. `0` selects the default search filter. Lives on `window.external`. |
| `AddGlobalFilter(filterID)` | Applies a filter to every iteration of that object type. One filter per type; adding replaces. Properties of a single object are not filtered. |
| `ClearAllGlobalFilters()` / `ClearGlobalFilterOfType(filterType)` | |
| `external.OpenWizard(siteID, dashboardID)` | Opens another dashboard and returns its `window` object, so you can seed its state or hook its events. |
| `SendWakeOnLANRequest(cids)` | Returns `"not implemented"` unless Wake-on-LAN is enabled. |
| `EnableWakeOnLAN(enable)` | Deployment-wide setting. Current value: `enabled of bes wakeonlan status`. |
| `GetCurrentDSN()` / `GetCurrentUser()` | The ODBC DSN and database login the Console is using. |
| `GetSelectedUnmanagedAssets()` / `ResetSelectedUnmanagedAssets()` | 11.x; undocumented |
| `CreateFastQuestion(applicabilityRelevance, question)` / `GetFastQuestionResults(questionID, outputFormat, startElement, numberOfElements, filter)` | 11.x; undocumented. The client-query mechanism behind "ask a question now" - the modern way to get live data without an Analysis. Verify behaviour on your Console before relying on it. |

From `common.js` (source it with `<script src="common.js"></script>`):
`ToggleSectionVisibility()`, `ToggleVisibility(id)`, `ExpandAll()`, `CollapseAll()`,
`ToggleAll(imageType)`, `ToggleCodeIndent()`, `ToggleDownloadDetailsVisibility(id)`.

## 11. `LoadPresentation`

```javascript
myDiv.innerHTML = LoadPresentation(path);
```

Loads a file and replaces its `<?relevance ?>` PIs. `<?BeginRefreshRelevance?>` blocks are not
processed. **On 11.x this has been observed to return the file without evaluating the PIs at
all** - see `gotchas.md` for a JavaScript fallback.

## 12. Running external programs (legacy, discouraged)

ActiveX from a dashboard is a real capability and a real risk: it runs arbitrary code with the
operator's rights, from content that a site gather can replace. Prefer an action on the endpoint
or a server-side integration. If a Console-local program genuinely is the only option:

```javascript
var fso   = new ActiveXObject("Scripting.FileSystemObject");
var shell = new ActiveXObject("WScript.Shell");
var tmp   = shell.ExpandEnvironmentStrings("%TEMP%");
```

- **Never run from the site directory.** A site gather overwrites it and your files vanish
  mid-run. Copy into a sub-folder of `%TEMP%` and run from there. The site directory is
  `document.getElementsByTagName('base')[0].href`.
- `shell.Run(cmd, windowStyle, waitForExit)` - the third argument is wait-or-not.
- `Microsoft.XMLDOM` is the lowest-common-denominator XML parser; newer ProgIDs must be probed
  for before use.
- Modern Consoles allow "ActiveX controls not marked as safe for scripting" through the Console
  host. Older ones needed an Internet-zone setting change, which weakens the whole machine -
  do not ask an operator to make it.
