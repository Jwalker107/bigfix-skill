# Inspector Cookbook

Ready-to-adapt client relevance by domain, written plural-first so nothing errors on a
machine where the thing is missing. Windows paths use `HKLM` style abbreviations, which
the registry inspectors accept (`HKEY_LOCAL_MACHINE` also works).

Confidence: the patterns here are the common idioms used across published BigFix content.
When an inspector name is unfamiliar or platform-specific, confirm with the
`search_inspectors` MCP tool or evaluate with `qna_eval_client_relevance` before shipping.

## Operating system and hardware (all platforms)

```text
name of operating system                       "Win11", "Win2022", "Linux Red Hat Enterprise Linux 9.4", "Mac OS X"
version of operating system as string          "10.0.26200" (Windows), kernel/OS version elsewhere
architecture of operating system               "x86_64", "ARM64", "aarch64"
windows of operating system / mac of operating system / unix of operating system
x64 of operating system                        Windows: true on 64-bit OS
computer name                                  short host name;  hostname;  dns name
brand string of main processor                 "Intel(R) Core(TM) ..."
number of processors ; speed of main processor
size of ram                                    bytes -> / (1024 * 1024) for MB
boot time of operating system ;  (now - boot time of operating system) / hour
pending restart                                boolean;  pending restart "name";  pending restart names
```

Windows build / release details from the registry (robust across client versions):

```text
(values "DisplayVersion" of keys "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" of native registry as string)
(values "CurrentBuild" of keys "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" of native registry as string)
(values "ProductName" of keys "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" of native registry as string)
```

## Windows registry

```text
native registry                 the OS-native view (64-bit on 64-bit Windows). Prefer this.
registry                        the agent's own view; on a 32-bit agent on 64-bit Windows this is the WOW6432Node view for HKLM\SOFTWARE
x64 registries ; x32 registries both views as a plural: (x64 registries; x32 registries)
```

```text
exists keys "HKLM\SOFTWARE\Vendor\App" of native registry
values "Version" of keys "HKLM\SOFTWARE\Vendor\App" of native registry as string
exists values "Enabled" whose (it as integer = 1) of keys "HKLM\SOFTWARE\Vendor\App" of native registry
names of values of keys "HKLM\SOFTWARE\Vendor\App" of native registry
names of keys of keys "HKLM\SOFTWARE\Vendor" of native registry             (subkey names)
(name of it, value "DisplayName" of it as string) of keys whose (exists values "DisplayName" of it) of keys "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall" of (x64 registries; x32 registries)
```

Installed software (the canonical pattern):

```text
exists keys whose (
  exists values "DisplayName" whose (it as string as lowercase starts with "7-zip") of it
  and exists values "DisplayVersion" whose (it as string as version >= "24.09" as version) of it
) of keys "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall" of (x64 registries; x32 registries)
```

Per-user hives: `keys of keys "HKEY_USERS" of native registry` then filter
`whose (name of it does not end with "_Classes")`. The agent runs as SYSTEM, so `HKCU` is
the SYSTEM profile, not the logged-on user's.

## Files and folders

```text
exists files "C:\Program Files\App\app.exe"
exists files "app.exe" of folders "C:\Program Files\App"
versions of files "C:\Program Files\App\app.exe"                    file version resource
versions of files "app.exe" of folders (program files x64 folder; program files x32 folder)
modification times of files "x" ;  sizes of files "x" ;  sha1s of files "x" ;  sha256s of files "x"
pathnames of files whose (name of it as lowercase ends with ".log") of folders "C:\Logs"
pathnames of descendants whose (name of it as lowercase ends with ".pst") of folders "C:\Users"   (slow: use sparingly)
exists lines whose (it as lowercase contains "error") of files "C:\app\app.log"
(now - modification time of it) > 30 * day of files ...
```

Well-known Windows folders: `system folder` (System32 as seen by the agent), `system x64 folder`,
`system x32 folder`, `windows folder`, `program files folder`, `program files x64 folder`,
`program files x32 folder`. For temp or ProgramData use the environment:
`folders (value of variable "ProgramData" of environment)`.

Agent folders (all platforms):

| Inspector | Path | Notes |
| --- | --- | --- |
| `pathname of storage folder of client` | `C:\Program Files (x86)\BigFix Enterprise\BES Client` (Windows default) | **Use this to access BESClient.exe and other binaries.** Root installation directory. |
| `pathname of client folder of current site` | `C:\Program Files (x86)\BigFix Enterprise\BES Client\__BESData\<sitename>` | Site-specific subdirectory; contains `__Download` for downloads and temp files. |
| `pathname of data folder of client` | `...\BES Client\__BESData` (Windows), `/var/opt/BESClient/__BESData` (Linux, verified) | **The `__BESData` folder itself.** Parent of both the per-site folders and `__Global`. Use it for anything shared across sites, including the `__Global\__MitigationToolkit\<engine>\{bin,signatures,results}` scan layout (`scan-toolkit.md`). Use the plural `data folders of client` mid-chain. |
| `folder "__Download" of client folder of current site` | `<sitename>\__Download` | Download and temp file staging area. |
| `pathname of parent folder of client` | Parent of storage folder | Parent directory of the client installation. |

**Common pattern — accessing BESClient.exe:**
```text
// In ActionScript:
parameter "BesExePath" = "{pathname of storage folder of client}\BESClient.exe"
```

Path separators: write Windows paths with backslashes; relevance does not escape them.
Unix paths: `files "/etc/ssh/sshd_config"`.

## Services and processes

```text
exists running services "wuauserv"                     Windows service by short name
exists services whose (display name of it = "Windows Update" and state of it = "Running")
start types of services "wuauserv"                     "Automatic", "Manual", "Disabled"
(name of it, state of it, start type of it) of services
exists processes whose (name of it as lowercase = "7zfm.exe")
exists running applications whose (name of it as lowercase = "outlook.exe")     Windows, user-visible apps
names of processes ;  (name of it, pid of it) of processes
```

Linux (systemd): `exists running services "sshd"` is supported on recent agents; if in doubt use
`exists processes whose (name of it = "sshd")` or read `lines of files "/run/sshd.pid"`.

## Users and sessions

```text
names of logged on users                               Windows
name of current user                                   Windows: the console user, if any
exists logged on users whose (name of it as lowercase = "domain\jdoe")
names of users                                         local account list (Windows / Unix)
```

Avoid putting personal data in Analysis properties unless the deployment's privacy rules allow it.

## Network

```text
addresses of ip interfaces whose (not loopback of it) of network           IPv4 + IPv6 as address objects
concatenation ", " of (addresses of ip interfaces whose (not loopback of it) of network as string)
cidr strings of ip interfaces whose (not loopback of it) of network
(mac address of it, name of it) of adapters whose (up of it) of network      Windows adapters
dns name ;  hostname
value of setting "__RelayServer1" of client                                 configured relay URL (if set)
```

## WMI (Windows)

```text
exists wmi
string values of selects "Name from Win32_Service where State = 'Running'" of wmi
(string value of property "Caption" of it) of select objects "* from Win32_OperatingSystem" of wmi
integer values of selects "NumberOfLogicalProcessors from Win32_Processor" of wmi
string values of selects "SerialNumber from Win32_BIOS" of wmi
```

WMI is slow; guard with `if exists wmi then ... else ...` and give the property a long
`EvaluationPeriod`. Quote WMI string literals with single quotes inside the WQL.

## Environment, settings, and the agent

```text
value of variable "PATH" of environment
values of settings "_BESClient_Log_Days" of client               client settings (plural-safe)
exists settings "MySetting" whose (exists value of it) of client
version of client as string
name of current site ;  names of sites
locked of action lock state                                      action lock
id of current action ;  parameter "name" of current action      (ActionScript context only)
```

## Scheduled tasks, event logs, certificates (Windows)

These inspectors exist but their names vary by client version (`scheduled tasks`,
`records of event log`, `certificates of ...`). Confirm with `search_inspectors` and test
with `qna_eval_client_relevance` on a Windows target before use.

## Linux package managers

```text
exists packages "openssl" of rpm                                   RPM-based
versions of packages "openssl" of rpm
(name of it, version of it as string) of packages of rpm
exists packages whose (name of it = "openssh-server") of debianpackage       Debian/Ubuntu
versions of packages whose (name of it = "openssh-server") of debianpackage
lines of files "/etc/os-release"
```

## macOS

```text
mac of operating system
version of operating system                             macOS version ("14.6.1" style on recent agents)
exists folders "/Applications/Google Chrome.app"
versions of files "Contents/Info.plist" of folders "/Applications/Google Chrome.app"   (use `key "CFBundleShortVersionString" of dictionary of file`)
```

## Text, fields and tuple strings

Reading a delimited file an action wrote is the normal way an Analysis reports what
a scan found. All forms below were evaluated on a live client evaluator.

| Need | Expression |
| --- | --- |
| Split a TAB-separated line | `substrings separated by "%09" of it` |
| First field | `preceding text of first "%09" of it` |
| Everything after the first field | `following text of first "%09" of it` |
| Last field | `following text of last "%09" of it` |
| Several values as one safe string | `tuple string of (it as string) of (<plural>)` |
| Read such a string back | `tuple string items of <string>` |

**`tuple string` is how you return more than one value per result without inventing
a delimiter.** It joins with `", "` and the *client* escapes any comma or
parenthesis inside a value, so the result survives a path like `/opt/x, y`:

```text
tuple string of (it as string) of ("alpha"; "beta, with comma")
  -> alpha, ( beta, with comma )
```

**Singular vs plural placement decides the shape of the property**, and this is the
part that is easy to get wrong:

```text
// ONE result: the whole plural collapsed into a single string
tuple string of (it as string) of ((<per-row expression>) of lines of <file>)
  -> ( php_detect, 1 ), ( node_detect, 0 )

// ONE RESULT PER ROW: the tuple applied to each element
(tuple string of (it as string)) of ((<per-row expression>) of lines of <file>)
  -> ( php_detect, 1 )
     ( node_detect, 0 )
```

Prefer the second for an Analysis property: the console can then filter and group on
individual rows instead of one long string. Nest the two to build a row from fields:

```text
(tuple string of (it as string)) of ((tuple string of (it as string) of (substrings separated by "%09" of it)) of lines of <file>)
```

An empty plural yields an empty string rather than an error, so a property built this
way reports nothing - not an error - on a machine that has no results file yet.
The linter warns `non-unique-risk` on `tuple string of` over a plural; that is the
intended use and the warning is advisory.

## Session relevance quick list (console / REST only)

```text
bes computers ;  bes fixlets ;  bes tasks ;  bes analyses ;  bes baselines ;  bes actions ;  bes sites ;  bes properties ;  bes computer groups
(name of it, id of it, last report time of it, operating system of it) of bes computers
values of results (bes property "Computer Name", bes computers whose (id of it = 12345))
relevant computers of bes fixlets whose (id of it = 123 and name of site of it = "MySite")
(name of it, state of it, (number of results whose (status of it = "Fixed") of it)) of bes actions whose (id of it = 987)
```

Use the `session_relevance_query` MCP tool to run these against the configured server; results
are scoped to that operator's permissions.
