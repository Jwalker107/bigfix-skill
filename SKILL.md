\---

name: bigfix-authoring

description: Guidelines and rules for authoring BigFix Relevance expressions and ActionScript.

triggers:

&#x20; - "bigfix"

&#x20; - "relevance"

&#x20; - "actionscript"

&#x20; - "fixlet"

\---



\# BigFix Authoring Standards



\## Relevance Principles

\- \*\*Plural Form:\*\* Default to plural inspectors unless an existence boolean is explicitly required:

&#x20; - Good: `names of services whose (start type of it = "auto")`

&#x20; - Avoid: `name of service "wuauserv"` (throws an error if missing)

\- \*\*Null Safety:\*\* Guard string parsing with `whose`:

&#x20; `tuple string items whose (it != "") of ...`



\## ActionScript Principles

\- \*\*Pre-Conditions:\*\* Always add relevance checks before critical alterations:

&#x20; `continue if {exists file "C:\\Temp\\update.exe"}`

\- \*\*Execution:\*\* Prefer `waithidden` or `runhidden` over standard `wait`/`run` to keep tasks silent.

\- \*\*Action Locks:\*\* Always capture return codes explicitly:

&#x20; `continue if {exit code of action = 0}`

