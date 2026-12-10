# JSON and JSONPath in Relevance

Relevance can parse JSON from a file or from a string built at run time, then pull values out with
`path` / `paths`. Its JSONPath is a **small subset**: plain keys and literal array indexes only.
Anything that selects more than one element by pattern fails at evaluation time.

Evidence: the examples below are real qna results supplied by the content author (query, answer,
and result type as shown). The version of qna and the client they ran on were not recorded.

## Syntax

```text
json of <string>                       : json value
path  <string> of <json value>         : json value   (singular)
paths <string> of <json value>         : json value   (plural)
```

Use `paths` by default (plural-first, like every other inspector); use `path` only when the path
is guaranteed to exist exactly once.

Embedded double quotes in a literal string are written `%22`:

```text
json of "{%22mitigations%22:[{%22mitigationId%22:%22x%22,%22state%22:%22active%22},{%22mitigationId%22:%22y%22,%22state%22:%22rolled_back%22}]}"
```

All examples below use that value, shortened to `<J>`.

## Paths that work

| Goal | Query | Answer | Type |
| --- | --- | --- | --- |
| Whole document | `path "$" of <J>` (`"$."` is equivalent) | `{"mitigations":[...]}` | singular json value |
| A key, as text | `(it as string) of path "$.mitigations" of <J>` | `[{"mitigationId":"x",...},...]` | singular string |
| Array index + key | `paths "$.mitigations[1].mitigationId" of <J>` | `y` | plural json value |
| Array length | `number of elements of paths "$.mitigations" of <J>` | `2` | singular integer |
| Last element | see below | `y` | plural json value |

Bracket notation is the way to address keys containing `.`, space, or other special characters:
`path "$['phoneNumber'][1]['type']" of json of <X>`. Escape a single quote in a key with a
backslash: `path "$['Steve\'s iPhone']" of json of "{ %22Steve's iPhone%22 : 4 }"` gives `4`.

### Last element of an array

JSONPath has no `[-1]` or `[(@.length - 1)]` here, so compute the index in relevance and build the
path string. The path is relative to the array value, not to `$` of the document:

```text
(paths ("$.[" & (number of elements of it - 1) as string & "].mitigationId") of it)
  of paths "$.mitigations" of <J>
```

(`it` is the array json value; the inner `it` in `number of elements of it` is the same value.)
Result: `y`.

## Paths that do NOT work

Every one of these fails at evaluation (not at parse), so `qna` accepts them and the Fixlet is
silently not relevant when it runs on a client.

| JSONPath feature | Example | Error |
| --- | --- | --- |
| Index slice | `$.mitigations[1:2:1].mitigationId` | `class NotANumeral` |
| Wildcard | `$.mitigations[*].mitigationId` | `class NotANumeral` |
| Recursive descent | `$..mitigationId` | `class InvalidJSONPath` |
| Script expression | `$.mitigations[(@.length - 1)].mitigationId` | `class NotANumeral` |
| Filter expression | `$.mitigations[?(@.state == 'rolled_back')].mitigationId` | `class NotANumeral` |

`NotANumeral` means the bracket content was not a plain integer: the engine only accepts a literal
number (or a quoted key) between `[` and `]`.

## Working around the limits

- **Need every element**: get the count with `number of elements of`, then address each index with a
  built path string as in the last-element example. Do not try `[*]`.
- **Need to filter by a field** (the `?(@.state == ...)` case): not expressible in the path. Read the
  fields you need per index and filter in relevance with `whose`. Or filter the elements directly:
  `elements whose (<filter on it>) of (paths "$.mitigations" of <J>)` (verified 2026-12-10; `it` is
  one array element). Put `whose` straight after `elements`; `elements of (paths ...) whose (...)`
  filters the paths instead - see `relevance.md` "Where `whose` binds".
- **Need a key at an unknown depth** (`$..key`): spell out the full path. If the shape varies, this
  is a sign the data should be flattened before relevance reads it.
- **Just need to know whether text is in the JSON**: regex on the raw string is sometimes simpler;
  see "matching inside JSON" in `reference/regex.md`.

## Checklist

- Wrap the result in `exists` / `number of` when the path may be missing; test the missing-key case
  in qna rather than assuming it returns an empty set.
- Convert with `as string`, `as integer`, etc. before comparing; the result is a json value, not a
  string.
- A path failing with `NotANumeral` or `InvalidJSONPath` means an unsupported JSONPath feature, not
  bad JSON.
