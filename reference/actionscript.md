# BigFix ActionScript Reference

ActionScript is the line-oriented command language the BES agent executes for an action.
It is the same on Windows, Linux, and macOS; only the programs you launch differ. The
MIME type for it in BES XML is `application/x-Fixlet-Windows-Shell` (yes, on every platform).

## 1. Structure and execution model

- One command per line. Blank lines are ignored. `//` starts a comment line.
- Commands are case-insensitive; convention is lower case.
- The agent **parses the whole script first** (syntax errors fail before anything runs), then
  executes line by line. A command that fails stops the action with status *Failed*.
- `{relevance}` anywhere on a line is **substituted when that line executes**, so later lines
  can see the results of earlier ones (`exit code of action`, files created, settings written).
- The substituted relevance must return a **single value** that casts to string. Collapse
  plurals with `concatenation`, `exists`, `number of`, etc.
- **Brace escaping:**
  - `{{` escapes `{` to prevent starting a relevance substitution (used for literal `{` outside substitutions, e.g., in embedded PowerShell).
  - `}}` escapes `}` **only when inside a relevance substitution** `{...}`, to prevent premature end of substitution. Do NOT escape `}` outside of relevance substitutions.
  - Inside relevance string literals, use `%7b` for `{` and `%7d` for `}`.
- The action runs as **SYSTEM** (Windows) or **root** (Unix) unless `override` changes the user.
- Paths with spaces must be quoted. `__Download`, `__createfile`, `__appendfile` are relative
  to the site's client folder and may be used unquoted as single tokens.

## 2. Downloads

Downloads are verified by hash and distributed through relays. **Compute hashes from the real
file; never guess them.**

```text
// Static, one line per file. Must appear before any other executable command.
prefetch 7z2409-x64.msi sha1:2951c45df76b27033eddb73e120d1b6d0536cc08 size:1987584 https://www.7-zip.org/a/7z2409-x64.msi sha256:ec6af1ea0367d16dde6639a89a080a524cebc4d4bedfe00ed0cac4b865a918d8

// Dynamic block: allows {relevance} substitution in names and URLs. Only comments,
// `parameter`, and `action parameter query` lines may precede it.
begin prefetch block
    parameter "ver"="24.09"
    add prefetch item name=7z.msi sha1=... size=1987584 url=https://example.invalid/{parameter "ver"}/7z.msi sha256=...
    add nohash prefetch item name=notes.txt url=https://example.invalid/notes.txt        // only if the site allows unhashed downloads
    collect prefetch items
end prefetch block

// Legacy forms (still work): download URL / download as NAME URL, then verify explicitly:
download as app.exe https://example.invalid/app.exe
continue if {(size of it = 1987584 and sha1 of it = "2951c4...") of file "app.exe" of folder "__Download" of client folder of current site}

// download now / download now as: fetch when the line executes (no pre-caching, no relay cache). Use sparingly.
```

Referencing downloaded files: `__Download\name` (Windows) or `__Download/name` (Unix). In
relevance: `file "name" of folder "__Download" of client folder of current site`.

`sha256` is optional in syntax but required when the deployment enforces SHA-256 downloads;
always include it. `size` is required for `prefetch` and `add prefetch item`.

`utility __Download\tool.exe` marks a download as a reusable utility cached for later actions.
`extract archive.bfa` unpacks a BigFix archive (BFArchive) into `__Download`.

## 3. Running programs

| Command | Blocks until exit | Visible window (Windows) | Notes |
| --- | --- | --- | --- |
| `wait <cmd>` | yes | yes | `exit code of action` available afterwards |
| `waithidden <cmd>` | yes | no | **default choice for installers and scripts** |
| `run <cmd>` | no | yes | fire and forget; exit code unknown |
| `runhidden <cmd>` | no | no | |
| `waitdetached` / `rundetached` | yes / no | n/a | child survives the agent restart (Unix) |
| `dos <cmd>` | yes | no | runs through the command interpreter (`cmd.exe /c`); built-ins like `del`, `copy`, redirection |

```text
waithidden msiexec.exe /i "__Download\7z2409-x64.msi" /qn /norestart
waithidden "{pathname of system x64 folder}\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "__Download\Configure.ps1"
waithidden "{pathname of storage folder of client}\BESClient.exe" /action:query
wait /bin/sh -c "chmod +x __Download/install.sh && __Download/install.sh > /tmp/install.log 2>&1"
dos del /q "C:\ProgramData\App\cache\*.tmp"
```

**Accessing the BESClient binary:**
To reference BESClient.exe or other binaries in the client installation directory:
```text
parameter "BesExePath" = "{pathname of storage folder of client}\BESClient.exe"
waithidden "{parameter "BesExePath"}" /...
```

`pathname of storage folder of client` resolves to:
- Windows: `C:\Program Files (x86)\BigFix Enterprise\BES Client` (default)
- Unix: `/opt/BESClient` or similar

⚠️ **Do not use `pathname of client folder of current site`** — that resolves to a
site-specific subdirectory like `<storage>\__BESData\<sitename>`, not the installation root.

### `override` block (per-command options)

```text
override wait
hidden=true
runas=currentuser          // agent (default) | currentuser | localuser
user=DOMAIN\svc_account    // with runas=localuser; pair with a SecureParameter for the password
password={parameter "secret" of action}
timeout_seconds=600        // kill and fail if exceeded
completion=job             // process (default) | job: wait for the whole process tree
wait "C:\Program Files\App\setup.exe" /S
```

Only the lines between `override wait|run` and the command are affected.

### Exit codes

```text
waithidden setup.exe /S
continue if {exit code of action = 0}                 // fail the action otherwise
continue if {exists (0; 3010) whose (it = exit code of action)}   // several acceptable codes
if {exit code of action = 3010}
    action requires restart "unique-marker"
endif
exit {exit code of action}                            // make the action's exit code the installer's
```

`exit code of action` refers to the most recent `wait`-family command. `exit <n>` ends the
script; non-zero marks the action Failed.

## 4. Flow control

```text
if {windows of operating system}
    waithidden ...
elseif {mac of operating system}
    wait ...
else
    exit 1
endif

continue if {exists files "C:\x"}          // stop (Failed) when false
pause while {exists processes whose (name of it as lowercase = "setup.exe")}   // poll until false (bounded by action expiry)
exit 0
```

`if`/`elseif`/`else`/`endif` may nest. Relevance inside them must be a singular boolean.

### Brace escaping rules

Braces have special meaning in ActionScript and must be handled carefully:

| Context | Rule | Example |
| --- | --- | --- |
| **Outside relevance, literal `{` needed** | Escape as `{{` | `createfile` with `$ErrorActionPreference = 'Stop'` → write as `$ErrorActionPreference = 'Stop'` (no escaping needed if no `{`), but `function Foo {` → write as `function Foo {{` |
| **Outside relevance, literal `}` needed** | Do NOT escape | `}` in PowerShell function bodies is literal and requires no escaping |
| **Inside relevance `{...}`, literal `}` needed** | Escape as `}}` | `{value where (it = "x}y")}` → `{value where (it = "x}}y")}` |
| **Inside relevance string literals** | Use `%7b` and `%7d` | `{concatenation " " of ("a", "x%7by%7d")}` |

**Common pattern — PowerShell with function bodies:**
```actionscript
createfile until __EOF_PS1__
function Write-Log ($Message) {
    "$Message" | Out-File -FilePath $LogFile -Append
}
try {
    # code here
} catch {
    Write-Log "Error: $_"
}
__EOF_PS1__
```

The `{` and `}` in PowerShell need no escaping because they're outside relevance substitutions.

**When NOT to escape closing braces:** If `}` appears only in embedded code (PowerShell, shell scripts, JSON, etc.) and never inside a `{relevance}` substitution, leave it as-is.

## 5. Files and folders

```text
createfile until END_OF_FILE
[Settings]
Server={value of setting "__RelayServer1" of client}
Literal brace: {{not substituted}}
END_OF_FILE
delete "C:\ProgramData\App\config.ini"          // copy/move fail if the destination exists
move __createfile "C:\ProgramData\App\config.ini"

delete __appendfile                               // appendfile appends; start clean
appendfile {now}: starting install on {computer name}
appendfile result={exit code of action}
copy __appendfile "{pathname of data folder of client}\__Global\Logs\myaction.log"   // __Global is under __BESData, not under the site folder

copy "src" "dst"      move "src" "dst"      delete "path"        // single files only, no wildcards (use dos for wildcards)
folder create "C:\ProgramData\App"            folder delete "C:\ProgramData\App\tmp"   // delete is recursive
```

The `until` marker must be a token that does not appear in the content. Content is substituted
line by line, so braces inside must be escaped as `{{`.

## 6. Registry (Windows)

```text
regset "[HKEY_LOCAL_MACHINE\SOFTWARE\Vendor\App]" "Enabled"=dword:00000001
regset "[HKEY_LOCAL_MACHINE\SOFTWARE\Vendor\App]" "Path"="C:\Program Files\App"
regset "[HKEY_LOCAL_MACHINE\SOFTWARE\Vendor\App]" "Note"="say %22hi%22"      // %22 for quotes in values
regdelete "[HKEY_LOCAL_MACHINE\SOFTWARE\Vendor\App]" "Enabled"
regset64 ... / regdelete64 ...                                                 // force the 64-bit view regardless of redirection
action uses wow64 redirection false                                            // all later file/registry access uses the native 64-bit view
action uses wow64 redirection {not x64 of operating system}                    // equivalent, platform-agnostic
```

Key path uses `HKEY_LOCAL_MACHINE` style in `regset` (the full name, inside square brackets).
Types: `dword:`, `hex:` (REG_BINARY), `hex(2):` (REG_EXPAND_SZ), `hex(7):` (REG_MULTI_SZ), plain
quoted string (REG_SZ). `regset` creates missing keys.

## 7. Client settings and the agent

```text
setting "_BESClient_Log_Days"="14" on "{parameter "action issue date" of action}" for client
setting delete "MyCustomSetting" on "{parameter "action issue date" of action}" for client
relay select                                  // force relay reselection now
notify client ForceRefresh                    // re-evaluate all content immediately
```

The `on "<time>"` stamp decides which of two competing writes wins (newer wins); use the
action issue date, not `{now}`, so retried actions do not overwrite a newer value.

## 8. Restarts and shutdowns

```text
action requires restart                         // mark Pending Restart; the console may reboot per policy
action requires restart "marker"                // named; relevance `pending restart "marker"` sees it
action may require restart "marker"             // only if the OS also reports one is pending
restart 60                                      // reboot in 60 seconds (shows the UI)
shutdown 60
```

Pair every `action requires restart "<marker>"` with `not pending restart "<marker>"` in the
Fixlet/Task relevance so the content stops being relevant until the reboot happens.

## 9. Parameters

```text
parameter "logdir"="{pathname of data folder of client}\__Global\Logs"
appendfile {parameter "logdir"}

// Console prompt when the action is taken (value stored in the action):
action parameter query "InstallDir" with description "Install directory" and with default value "C:\App"
waithidden setup.exe /D={parameter "InstallDir" of action}

// Secure parameters (encrypted in the action, decrypted on the endpoint; defined in the Action XML as <SecureParameter>):
override wait
runas=localuser
user=.\localadmin
password={parameter "adminpw" of action}
wait cmd.exe /c whoami
```

### A parameter is defined once

A `parameter` name can be assigned **once on the code path the client actually executes**. The
value cannot be re-applied or changed later in the script. A second assignment fails at run time,
and the action stops:

```text
Command failed (parameter add exists) parameter "SRC" = "C:\...\__Download\results.base.json" (action:199011)
```

It applies whenever the statement is executed, so these all fail:

```text
// WRONG: SRC assigned, then assigned again when the branch runs
parameter "SRC" = "{parameter "RFILE"}"
if {not exists file (parameter "RFILE")}
	parameter "SRC" = "{parameter "WORK"}\empty.json"
endif

// WRONG: reassigning in straight-line code
parameter "state" = "waiting"
parameter "state" = "running"
```

A value that depends on a condition belongs inside `if` / `else` / `endif`, one assignment per
branch, so only one of them runs on a given client:

```text
// RIGHT: exactly one assignment executes
if {not exists file (parameter "RFILE")}
	parameter "SRC" = "{parameter "WORK"}\empty.json"
else
	parameter "SRC" = "{parameter "RFILE"}"
endif
```

To record progress over time, give every step its own name:

```text
parameter "execution_progress_1" = "waiting"
parameter "execution_progress_2" = "downloading"
parameter "execution_progress_3" = "running"
parameter "execution_progress_4" = "completed"
```

Assignments in different branches of one `if`/`elseif`/`else` chain are fine; two separate `if`
blocks that can both run are not. `validate_bes.py` warns on a name that can be assigned twice
on one path (it skips `createfile` bodies).

`parameter "x"` is script-local for this run; `parameter "x" of action` reads values stored
with the action (prompted or set via REST). Never put secrets in plain `parameter` lines or
in `createfile` content that lands on disk.

## 10. Cross-platform patterns

```text
// Shell script on Unix/macOS
delete __createfile
createfile until __EOF__
#!/bin/sh
set -e
echo "hello from {computer name}" >> /var/log/myaction.log
__EOF__
delete /tmp/myaction.sh
move __createfile /tmp/myaction.sh
wait chmod 700 /tmp/myaction.sh
wait /tmp/myaction.sh
continue if {exit code of action = 0}
delete /tmp/myaction.sh

// PowerShell on Windows (write the script, then run it hidden)
delete __createfile
createfile until __EOF__
$ErrorActionPreference = 'Stop'
Set-ItemProperty -Path 'HKLM:\SOFTWARE\Vendor\App' -Name Enabled -Value 1 -Type DWord
__EOF__
delete "{pathname of client folder of current site}\__Download\Configure.ps1"
move __createfile "{pathname of client folder of current site}\__Download\Configure.ps1"
waithidden "{pathname of system x64 folder}\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{pathname of client folder of current site}\__Download\Configure.ps1"
continue if {exit code of action = 0}

// Platform branch in one script
if {windows of operating system}
    waithidden msiexec.exe /i "__Download\app.msi" /qn
elseif {mac of operating system}
    wait /usr/sbin/installer -pkg "__Download/app.pkg" -target /
else
    wait /bin/sh -c "rpm -Uvh __Download/app.rpm || dpkg -i __Download/app.deb"
endif
continue if {exit code of action = 0}
```

In `createfile` content, PowerShell `${var}` and `$( )` are fine, but every `{` must be `{{`.

## 11. Safety and quality checklist

- Download: `prefetch`/`add prefetch item` with sha1, sha256, size from the real file.
- Run: `waithidden`, quoted paths, `continue if {exit code of action = 0}` (or the explicit allow-list).
- Idempotent: relevance stops the action re-running; the script tolerates a half-done state.
- Restart: `action requires restart "<marker>"` paired with `not pending restart "<marker>"`.
- 64-bit: `action uses wow64 redirection false` before touching `Program Files` or `HKLM\SOFTWARE` from a 32-bit agent; `regset64` where needed.
- Settings: `on "{parameter "action issue date" of action}"`.
- Secrets: `SecureParameter` + `override` only; never in `createfile` or `appendfile` or logs.
- No destructive wildcards (`dos del /s /q`) on user paths; prefer explicit `delete` of known files.
- Logs: `appendfile` to `{pathname of data folder of client}\__Global\Logs` so the client log and your log live together.
- Scans: engine, inputs and output under `{pathname of data folder of client}\__Global\__MitigationToolkit\<engine>\{bin,signatures,results}`; delete the old result before scanning (`scan-toolkit.md`).
- Comments: `//` above each block explaining *why*, not *what*.
