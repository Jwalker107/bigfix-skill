# Presentation Relevance

Presentation relevance is **session relevance** evaluated by the Console on behalf of a page.
It is the same grammar as client relevance but a different inspector library - `bes computers`,
`bes fixlets`, `bes actions`, `current console user`, `current wizard`. The parent
`bigfix-skill`'s `reference/relevance.md` covers the language; this file covers how a page gets
at it.

## 1. Three ways to evaluate, and when to use each

| Mechanism | Runs | Returns | Use it for |
| --- | --- | --- | --- |
| `<?relevance expr ?>` | **once**, as the page loads | HTML spliced into the document, escaped | static text and markup known at load time |
| `EvaluateRelevance(expr)` | when called, synchronously | `string`, or an array of strings for a plural | anything that depends on user input; Web Reports compatibility |
| `Relevance(expr)` | when called, synchronously | **native** JS types, tuples preserved | numbers, booleans, tuples - anything you will compute with |
| `Relevance(expr, callbacks)` | when called, in the background | via `success(result)` | slow queries that would otherwise freeze the Console |

**A multi-page Wizard loads once.** Every `<?relevance ?>` in every page is evaluated before the
user sees page 1, so a PI can never reflect a choice made on an earlier page. Use a function
call instead.

`<?relevance ?>` is much faster in Web Reports, where each `EvaluateRelevance()` is a separate
HTTP request. In the Console the difference is small.

### `EvaluateRelevance`

```javascript
try {
    document.getElementById("count").innerText = EvaluateRelevance("number of bes computers");
} catch (e) {
    bfLog("ERROR", "relevance failed: " + (e.description || e.message || e));
}
```

- Singular expression gives a `string`; plural gives an array of strings. **Everything is a
  string**, including numbers and booleans - `"3"`, `"True"`.
- Results are **not** HTML-escaped unless the expression ends in `as html`.
- An invalid expression **throws**. `e.description` carries the relevance error text in IE.
- Available in both the Console and Web Reports.

### `Relevance`

```javascript
var n = Relevance("number of bes computers");        // number 3, not "3"
var t = Relevance('(1, "a", true)');                 // array [1, "a", true] - tuple preserved
var p = Relevance("(3;1;2)");                        // special plural array
```

The plural result is **not** a JavaScript `Array`. It is a host array type that is faster and
smaller, and it supports:

| Member | Behaviour |
| --- | --- |
| `length` | as `Array.length` |
| `[i]` | read-only index; gives the native type, or a native array for a tuple |
| `sort()` | as `Array.sort()`; tuples compare lexicographically |
| `sort(fn)` | as `Array.sort(fn)`, with native types passed to `fn` |
| `sort(i)` | sort by the i'th tuple item |
| `sort(i, fn)` | sort by the i'th tuple item with a comparator |
| `toArray()` | copy to a real JS array |

`instanceof Array` is false and `Array.prototype` methods other than those listed are absent.
Call `toArray()` before doing anything else to it.

Asynchronous form - use it for anything that touches every computer:

```javascript
Relevance("number of bes computers", {
    success: function (result) { bfLog("OK", "count " + result); },
    failure: function (error)  { bfLog("ERROR", String(error)); }
});
```

Omit the callback object and it evaluates synchronously and returns the value.

## 2. The `html` type

Relevance has an `html` type: a string that knows it is markup. Casting `string` to `html`
escapes `<`, `>` and `&`. The results of a `<?relevance ?>` PI are converted to `html` before
being spliced in, which is why a PI cannot inject markup by accident.

```text
<?relevance name of company ?>                 -> AT&amp;T
<?relevance "<h1>x</h1>" as html ?>            -> &lt;h1&gt;x&lt;/h1&gt;
<?relevance html "<h1>x</h1>" ?>               -> <h1>x</h1>     (unescaped - see the warning)
```

The `html` **indexed property** (`html "..."`) marks a string as already-safe markup and skips
escaping. Avoid it: a retrieved property whose value came from an endpoint is attacker-
controlled, and `html (result from ...)` is a script-injection vector into the operator's
Console. Report plain text and format it in the page instead.

Concatenation of `html` with `string` escapes the string half, as you would want. List items
must share a type, so `concatenation of (html "<h1>"; name of company; html "</h1>")` is a type
error - cast the middle one with `as html`.

### HTML tag inspectors

These generate markup without the `html` indexed property, and escape their contents:

```text
<?relevance html tag "h1" of name of company ?>                 -> <h1>AT&amp;T</h1>
<?relevance html tag "h1 id='co'" of name of company ?>         -> <h1 id='co'>AT&amp;T</h1>
<?relevance h1 of name of company ?>                            -> <h1>AT&amp;T</h1>
<?relevance h1 "class='x'" of name of company ?>                -> <h1 class='x'>AT&amp;T</h1>
```

Shorthand properties exist for: `html head title meta body div span address h1 h2 h3 h4 h5 h6
em strong dfn code samp kbd var cite abbr acronym blockquote q sub sup p pre ins del ul ol li
dt dd table caption thead tfoot tbody colgroup col tr th td link base tt i b big small`.

`a` is a relevance keyword, so the anchor shorthand is **`anchor`**:

```text
<?relevance anchor "href='http://example.com'" of "click" ?>    -> <a href='http://example.com'>click</a>
```

Aggregating forms over a plural: `ordered list of`, `unordered list of`, `definition list of`.
`definition list` alternates `dt` and `dd`, so feed it name/value tuples.

```text
<?relevance definition list of (name of it; free space of it as string) of drives ?>
```

### The "double it" problem

Inside `html tag "...attr..."`, `it` refers to the tag's contents, which collides when you want
`it` from an outer clause. Use the comma form instead:

```text
html tag (<name>, <contents>)
html tag (<name>, attr list of (<name1>, <value1>; ...), <contents>)

html tag ("h1", attr list of ("id", "AT&T"), "AT&T")
```

## 3. Refreshing

**Web Reports does not refresh.** These mechanisms are Console-only; in Web Reports they are
harmless no-ops.

### Refresh blocks

Wrap the part of the document that should re-render:

```xml
<?BeginRefreshRelevance id="OpenActions" ActionResults="00:01:00" Actions="00:00:00" ?>
  <?relevance (link of it & " (" & (number of results of it as string) & ")" & br) of
              bes actions whose (state of it is "Open") ?>
<?EndRefreshRelevance id="OpenActions" ?>
```

- The opening PI becomes a `<span>` and the closing one `</span>`, and the span's contents are
  replaced wholesale on refresh. **That span changes your layout** - a block element inside it
  may render differently than you expect.
- The default id is `__DRRSN`, so without an `id` attribute you can have only one block. Ids
  must match between the two PIs; blocks nest freely because they are matched by id.
- Attributes name the change signals that trigger a refresh, with a minimum interval in
  `HH:MM:SS`. `00:00:00` means "every time". With no attributes, **every** signal triggers it,
  which on a large deployment is a refresh storm.

### Signals

Used both as refresh-block attributes and as the `signalName` of `RegisterRefreshHandler`:

| Signal | Fires when |
| --- | --- |
| `Computers` | a computer is added or removed |
| `ReportTimes` | a computer's last report time changes |
| `ExternalContent` | subscribed external site content changes |
| `CustomContent` | custom content is added, removed or edited; also analysis activation |
| `Actions` | an action is taken, stopped or restarted |
| `ActionResults` | a client reports action status |
| `FixletResults` | a client reports fixlet relevance |
| `PropertyResults` | a client reports a retrieved property value |
| `RefreshCycle` | end of every refresh cycle, changed or not |
| `ManualRefresh` | only via `ManualRefresh()` |

Refreshes happen at the end of a refresh cycle, not when the change is detected. Name the
signals you actually depend on and give each a sane minimum interval.

### Manual refresh

```html
<?BeginRefreshRelevance id="Clock" ManualRefresh="00:00:00" ?>
  <p>The time is <?relevance now ?></p>
<?EndRefreshRelevance id="Clock" ?>
<button onclick='ManualRefresh("Clock")'>Refresh</button>
```

`ManualRefresh()` and `ManualRefresh("")` both target the unnamed block; `ManualRefreshAll()`
refreshes every block. **Do not put the button that calls `ManualRefresh` inside the block it
refreshes** - replacing the script that is running confuses IE.

### Refresh handlers in script

```javascript
function onConsoleRefresh() {
    var signal = document.getElementById("theRegisterRefreshSignalName").innerText;
    bfLog("INFO", "refresh signal " + signal);
    redrawCounts();
}
```

```html
<div id="myRefreshHandler" style="display: none" onclick="onConsoleRefresh();"></div>
<script language="javascript">RegisterRefreshHandler("myRefreshHandler", "");</script>
```

The Console fires `onclick` on that element when the named signal arrives; an empty
`signalName` means any signal. The signal name is written into
`theRegisterRefreshSignalName.innerText`, and the handler can be called repeatedly when several
signals fire. In Web Reports the handler is never called.

### `RegisterRelevance`

```javascript
RegisterRelevance('exists private variable "Ready" of current wizard', {
    success: function (r) { if (String(r).toLowerCase() === "true") { onReady(); } },
    failure: function (e) { bfLog("ERROR", String(e)); }
}, "readyWatch");
```

Fires `success` whenever the dashboard data store changes **and** the expression is true.
Re-registering the same `id` replaces the pair; the only way to unregister is to re-register
that `id` with the expression `"false"`. On 11.x the callback also fires immediately after
registration, with `false` - so check the value, do not assume a call means the condition was
met.

## 4. Links to Console documents

`bes fixlet`, `bes computer`, `bes action` and `bes user` all have a `link` property:

```text
link of bes fixlets whose (id of it is 0)            -> <A href="linkid:openfixlet(0,0)">Name</A>
link "Click Here" of bes fixlets whose (id of it is 0)
link (b of "Click Here") of bes fixlets whose (id of it is 0)
link href of bes fixlets whose (id of it is 0)       -> linkid:openfixlet(0,0)
```

Use the inspector rather than hand-writing `linkid:` URLs. Web Reports implements the same
inspectors to produce Web Reports URLs, so inspector-generated links are portable and
hand-written ones are not.

## 5. Context detection

```text
in console context
in web reports context
```

Both are global booleans. Use them to skip Console-only APIs rather than letting them throw.

## 6. Dashboard variables

Each dashboard has its own namespace in the database, so a variable called `Settings` in one
dashboard does not collide with `Settings` in another. A variable is **private** (scoped to one
operator) or **shared** (one value for the deployment).

### Writing

```javascript
var dashID = EvaluateRelevance("dashboard id of current wizard");

StoreVariable( dashID, "ShowFoo", "Yes", true );   // true = private
StorePrivateVariable( dashID, "ShowFoo", "Yes" );
StoreSharedVariable( dashID, "ShowBar", "No" );

DeleteVariable( dashID, "ShowFoo", true );
DeletePrivateVariable( dashID, "ShowFoo" );
DeleteSharedVariable( dashID, "ShowBar" );
```

The fourth argument of `StoreVariable` defaults to `false`, i.e. shared.

List the ids of every dashboard with `dashboard ids of bes wizards`.

### Reading

```text
private variable "ShowFoo" of current wizard
shared  variable "ShowBar" of current wizard
shared  variables "ShowBar" of bes wizards
exists private variable "ShowFoo" of current wizard
```

Values are strings. Serialize anything structured as JSON and parse it back.

### Web Reports differences

Web Reports evaluates these asynchronously and `StoreSharedVariable` / `DeleteSharedVariable`
take two extra optional arguments:

```javascript
StoreSharedVariable( dashID, name, value, callback, databaseId );
```

- `callback` is `{ success: function(o){}, failure: function(o){} }`. Omitted, Web Reports uses
  a default that shows its standard error UI on failure.
- `databaseId` picks one aggregated database. Omitted, the write goes to **all** of them.
- Only an admin may modify shared data from Web Reports. A dashboard that may be viewed by a
  non-admin must not attempt the write - check first rather than letting it error.

## 7. Statistical properties

A retrieved property can keep statistics if it is `integer`, `boolean` or `floating point`.
Set `KeepStatistics="true"` on the `Property` element of the Analysis (the old MIME form is the
header `X-Keep-Statistics: true`). `KeepStatistics` on any other type is ignored. Plural
properties are fine - `free spaces of drives` yields statistics over every drive on every
computer.

## 8. Discovering inspectors

In the presentation debugger (Debug menu):

```text
properties whose (direct object type of it as string starts with "bes")
```

`bf-root-server search-inspectors` and `session-relevance-query`, where available, are faster
and testable from a script.
