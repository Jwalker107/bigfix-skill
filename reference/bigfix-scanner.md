# BigFix Scanner results (`bf-scanner.db`)

BigFix Scanner is a service that runs on a schedule on the managed endpoint and maintains a
SQLite database holding a cache of installed software packages and of the scanned filesystem.
Relevance reads that database directly with the `sqlite database` inspector, so "is this file
anywhere on the disk" and "is this package installed" become a query against a cache instead of
a filesystem walk at evaluation time.

This is **not** the `__MitigationToolkit\bigfix-scanner` layout in
[scan-toolkit.md](scan-toolkit.md). That layout is for scans your own Task runs and whose result
files your Task writes. Here the Scanner service owns the schedule and the database, and content
only reads it.

Everything marked *(verified)* below was evaluated with qna on Windows 11, BigFix client
11.0.6.137, on 2026-11-24. Linux and macOS were not tested for this reference. User and domain
names in the sample output are replaced with `USER.NAME` and `DOMAINNAME`.

## Is there anything to query?

One expression, the same on every operating system - the chain uses `folders` steps, so it
contains no path separator:

```text
exists sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: True
I: boolean
```

On Windows the file resolved to
`C:\Program Files (x86)\BigFix Enterprise\BES Client\tools\scanner\db\bf-scanner.db` *(verified)*.

Use this as the applicability gate of any Fixlet, Task or Analysis that reads Scanner data. The
chain is plural throughout, so on an endpoint with no Scanner database it returns `False`, and
every query below returns no rows rather than an error *(verified with a non-existent file name)*.

## Query shape

```text
rows of statements "<SQL>" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

| Step | Type | Notes |
| --- | --- | --- |
| `sqlite databases of <file>` | `sqlite database` | opens the file |
| `statements "<SQL>" of <sqlite database>` | statement | one SQL statement; query the `api_*` views only |
| `rows of <statement>` | `sqlite row` | one result per row |
| `column <n> of <row>` / `column "<name>" of <row>` | `sqlite column` | zero-based index, or the column name from the `SELECT` list |

Rules that follow from how these inspectors behave *(all verified)*:

- **Address columns; do not split the row string.** A `sqlite row` prints as comma-separated
  text in which a value containing a comma is wrapped in double quotes and embedded quotes are
  doubled: `"GitHub, Inc.",Git LFS version 3.4.1,...` and
  `"""C:\Users\USER.NAME\AppData\Local\Google\Cloud SDK"""`. Splitting on `,` mis-assigns fields.
- **Cast through string.** `column 0 of it as string` works. `column 1 of it as integer` fails
  with `The operator "integer" is not defined`; write `column 1 of it as string as integer`.
- **Write `%` as `%25`.** `%` starts an escape in a relevance string literal, so a SQL `LIKE`
  wildcard written bare fails with `A string constant had an improper %-sequence`. Use
  `LIKE 'Python 3.1%25'`. `_` needs no escaping.
- **SQL strings use single quotes**, which need no escaping inside the relevance literal.
- **`LIKE` with no wildcard is a case-insensitive match** (SQLite behaviour for ASCII), which is
  why the examples use `name like 'java.exe'`. `name = 'java.exe' COLLATE NOCASE` also works.
- **A missing database is quiet; a missing view is not.** Querying a view that does not exist
  errors: `The expression could not be evaluated: no such table: api_no_such_view`. Stay on the
  documented views, and expect an error rather than an empty result on a Scanner version that
  lacks one.
- **Filter in SQL, not in `whose`.** The file view held 968,395 rows on the test machine. A
  query filtered on `name` evaluated in about 8 ms; a query that counted every row of the three
  main views took 557 ms. Put the predicate, `LIMIT` and `ORDER BY` in the statement.

## Views

Column names, types and value lists are from the HCL BigFix Scanner Service Developer Guide
(11.0), retrieved 2026-11-24. Descriptions are paraphrased. "Observed" notes are from the test
machine and are not vendor documentation.

- Package information: <https://help.hcl-software.com/bigfix/11.0/BigFix_Scanner/BigFix_Scanner/developer/API_views_Package_Information.html>
- File system information: <https://help.hcl-software.com/bigfix/11.0/BigFix_Scanner/BigFix_Scanner/developer/API_view_file_system.html>

### `api_package_data` - installed packages

| Column | Type | Meaning |
| --- | --- | --- |
| `vendor` | Text | Vendor name of the package |
| `name` | Text | Package name |
| `version` | Text | Package version |
| `path` | Text | Installation path |
| `source_type` | Text | Registry source type: `REG32` or `REG64` for packages in the Uninstall registry hive, `SPECIAL` for other packages |
| `source_id` | Text | The Uninstall registry key name; `*` for other packages |
| `install_date` | Text | Installation date |
| `user` | Text | Set for a per-user installed application |
| `flags` | Text | `P` = patch or update, `H` = hidden, empty = regular |
| `updated_at` | Datetime | Database update timestamp, UTC |

Observed on Windows (165 rows):

- `source_type` / `flags` distribution: `REG32` 24 regular + 33 `H`; `REG64` 57 regular + 50 `H`;
  `SPECIAL` 1 (the operating system itself, `source_id` `*`). No `P` rows on this machine.
- `user` is empty for machine-wide installs and `DOMAINNAME/USER.NAME` (forward slash) for
  per-user installs.
- `install_date` is `YYYY-MM-DD 00:00:00` or empty. `vendor`, `version` and `path` can be empty.
- `version` is free text: `17.14.13 (August 2025)`, `3.14-64`, `5.17.5 (31030)`. See "Version
  casts" below.
- The documented values describe Windows registry sources. What the columns hold on Linux and
  macOS is not documented on that page and was not tested.

### `api_fsmon_file_info` - scanned files

| Column | Type | Meaning |
| --- | --- | --- |
| `path` | Text | Directory that contains the file (no trailing separator observed) |
| `name` | Text | File name |
| `size` | Integer | Size in bytes |
| `updated_at` | Datetime | Timestamp of scan completion |

### `api_fsmon_dir_info` - scanned directories

| Column | Type | Meaning |
| --- | --- | --- |
| `path` | Text | Directory path |
| `updated_at` | Datetime | Timestamp of scan completion |
| `n_files` | Integer | Number of files under the directory |
| `n_dirs` | Integer | Number of subdirectories under the directory |
| `dir_level` | Integer | Depth from the root |
| `scan_duration_us` | Float64 | Full directory scan time, microseconds |

### `api_fsmon_scan_stats` - one row per scan iteration

| Column | Type | Meaning |
| --- | --- | --- |
| `scan_iteration` | Integer | Sequence number of the scan |
| `count_dirs` | Integer | Directories scanned in this iteration |
| `count_files` | Integer | Files scanned in this iteration |
| `duration` | Time | Scan duration as `HH:MM:SS` |
| `db_size_bytes` | Integer | Size of the cache after the scan, bytes |
| `updated_at` | Datetime | Scan timestamp |

### `api_fsmon_task_status` - state of the cache

| Column | Type | Meaning |
| --- | --- | --- |
| `updated_at` | Datetime | Timestamp of scan completion |
| `status` | Text | Cache state. The values are not enumerated in the documentation; `OK` was observed |

### Other views

The database on the test machine exposed 30 `api_*` views. Only the five above are documented on
the two pages this reference is built from. The rest (`api_dev_*`, `api_procmon_*`,
`api_eventmon_events`, `api_cache_status`, `api_aggr_metrics`, `api_external_provider_input`)
were not examined; do not build content on them without their documentation. List what an
endpoint has with:

```text
rows of statements "SELECT name, type FROM sqlite_master WHERE name LIKE 'api_%25' ORDER BY name" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

## Worked examples: files

### 1. Find files by name

```text
rows of statements "SELECT path, name FROM api_fsmon_file_info WHERE name like 'java.exe'" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: C:\Program Files\Eclipse Adoptium\jdk-25.0.2.10-hotspot\bin,java.exe
A: C:\Users\USER.NAME\.vscode-bak\.vscode\extensions\redhat.java-1.53.0-win32-x64\jre\21.0.10-win32-x86_64\bin,java.exe
A: C:\Users\USER.NAME\.vscode-bak\.windsurf\extensions\redhat.java-1.53.0-win32-x64\jre\21.0.10-win32-x86_64\bin,java.exe
A: C:\github\github02\oracle_downloader\jre\bin,java.exe
A: C:\Users\USER.NAME\.vscode\extensions\redhat.java-1.58.0-win32-x64\jre\25.0.4.1-win32-x86_64\bin,java.exe
A: C:\samples\jdk-8u511-windows-i586\jdk1.8.0_511\bin,java.exe
A: C:\samples\jdk-8u511-windows-i586\jdk1.8.0_511\jre\bin,java.exe
A: C:\samples\jdk-8u511-windows-x64\jdk1.8.0_511\bin,java.exe
A: C:\samples\jdk-8u511-windows-x64\jdk1.8.0_511\jre\bin,java.exe
A: C:\samples\jre-8u511-windows-i586\jre1.8.0_511\bin,java.exe
A: C:\samples\jre-8u511-windows-x64\jre1.8.0_511\bin,java.exe
A: C:\samples\ibm-semuru-jre\bin,java.exe
I: sqlite row
```

### 2. Build a qualified pathname

`path` and `name` are separate columns. Join them with the platform's separator:

```text
(concatenation (if windows of operating system then "\" else "/") of (column 0 of it as string; column 1 of it as string)) of rows of statements "SELECT path, name FROM api_fsmon_file_info WHERE name like 'java.exe'" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: C:\Program Files\Eclipse Adoptium\jdk-25.0.2.10-hotspot\bin\java.exe
A: C:\Users\USER.NAME\.vscode-bak\.vscode\extensions\redhat.java-1.53.0-win32-x64\jre\21.0.10-win32-x86_64\bin\java.exe
...                                                     (12 results, same order as example 1)
A: C:\samples\ibm-semuru-jre\bin\java.exe
I: string
```

### 3. Turn the cached path into a filesystem object

`files (it)` instantiates a `file` from each pathname, which opens up the ordinary filesystem
inspectors - `version`, `sha256`, `modification time`, `size`:

```text
(pathname of it, version of it) of (files (it)) of (concatenation (if windows of operating system then "\" else "/") of (column 0 of it as string; column 1 of it as string)) of rows of statements "SELECT path, name FROM api_fsmon_file_info WHERE name like 'java.exe'" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: C:\Program Files\Eclipse Adoptium\jdk-25.0.2.10-hotspot\bin\java.exe, 25.0.2.0
A: C:\Users\USER.NAME\.vscode-bak\.vscode\extensions\redhat.java-1.53.0-win32-x64\jre\21.0.10-win32-x86_64\bin\java.exe, 21.0.10.0
A: C:\Users\USER.NAME\.vscode-bak\.windsurf\extensions\redhat.java-1.53.0-win32-x64\jre\21.0.10-win32-x86_64\bin\java.exe, 21.0.10.0
A: C:\github\github02\oracle_downloader\jre\bin\java.exe, 21.0.11.0
A: C:\Users\USER.NAME\.vscode\extensions\redhat.java-1.58.0-win32-x64\jre\25.0.4.1-win32-x86_64\bin\java.exe, 25.0.4.1
A: C:\samples\jdk-8u511-windows-i586\jdk1.8.0_511\bin\java.exe, 8.0.5110.32
A: C:\samples\jdk-8u511-windows-i586\jdk1.8.0_511\jre\bin\java.exe, 8.0.5110.32
A: C:\samples\jdk-8u511-windows-x64\jdk1.8.0_511\bin\java.exe, 8.0.5110.32
A: C:\samples\jdk-8u511-windows-x64\jdk1.8.0_511\jre\bin\java.exe, 8.0.5110.32
A: C:\samples\jre-8u511-windows-i586\jre1.8.0_511\bin\java.exe, 8.0.5110.32
A: C:\samples\jre-8u511-windows-x64\jre1.8.0_511\bin\java.exe, 8.0.5110.32
A: C:\samples\ibm-semuru-jre\bin\java.exe, 8.0.4.14
I: ( string, version )
```

This is the step that turns a cache hit into a fact. The database says where a file *was* at
the last scan; `files (it)` reads the file as it is *now*, and because `files` is plural a path
that has since been deleted simply drops out. A file created after the last scan is not found
at all. `version of it` is singular: on a file with no version resource it errors, so use
`versions of it` where that is possible (any non-Windows file, many Windows ones).

### 4. Fixlet relevance from the same chain

```text
exists (files (it)) whose (version of it < "21.0.11" as version) of (concatenation (if windows of operating system then "\" else "/") of (column 0 of it as string; column 1 of it as string)) of rows of statements "SELECT path, name FROM api_fsmon_file_info WHERE name like 'java.exe'" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: True
I: boolean
```

### 5. Columns by name, and an integer column

```text
(column 0 of it as string, column 1 of it as string as integer) of rows of statements "SELECT name, size FROM api_fsmon_file_info WHERE name like 'java.exe' LIMIT 2" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: java.exe, 50344
A: java.exe, 60752
I: ( string, integer )
```

`column "name" of it` and `column "size" of it` address the same columns by name.

### 6. Directories, and why a path prefix needs its separator

```text
rows of statements "SELECT path, n_files, n_dirs, dir_level, scan_duration_us, updated_at FROM api_fsmon_dir_info WHERE path LIKE 'C:\Program Files\Git%25' AND dir_level <= 3 LIMIT 5" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: C:\Program Files\Git,7,7,2,403045554,2026-11-21 17:41:12.274
A: C:\Program Files\GitHub CLI,1,0,2,14192,2026-11-21 17:34:54.835
A: C:\Program Files\Git LFS,3,0,2,9810,2026-11-21 17:34:54.831
A: C:\Program Files\Git\,7,7,3,28735609,2026-03-10 23:59:51.661
A: C:\Program Files\Git\usr,0,6,3,18651085,2026-11-21 17:34:54.820
I: sqlite row
```

Two things to take from that output. `LIKE '...\Git%25'` also matched `GitHub CLI` and
`Git LFS`; to mean "under this directory", match the directory itself with `=` and its children
with `LIKE '...\Git\%25'`. And the same directory appears twice, once with a trailing separator
and an eight-month-old `updated_at`: rows are not guaranteed unique per directory, so check
`updated_at` before trusting a row.

## Worked examples: packages

### 7. Installed applications

```text
rows of statements "SELECT vendor, name, version, path, source_type, source_id, install_date, user, flags FROM api_package_data" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

Excerpt - 12 of the 165 rows returned:

```text
A: Igor Pavlov,7-Zip 24.09 (x64),24.09,C:\Program Files\7-Zip\,REG64,7-Zip,,,
A: The Git Development Community,Git,2.43.0,C:\Program Files\Git\,REG64,Git_is1,2024-01-23 00:00:00,,
A: "GitHub, Inc.",Git LFS version 3.4.1,3.4.1,C:\Program Files\Git LFS\,REG64,{286391DE-F778-44EA-9375-1B21AAA04FF0}_is1,2024-03-18 00:00:00,,
A: Microsoft Corporation,Microsoft Edge,158.0.4370.33,C:\Program Files (x86)\Microsoft\Edge\Application,REG32,Microsoft Edge,2026-11-21 00:00:00,,
A: Microsoft Corporation,Visual Studio Build Tools 2022,17.14.13 (August 2025),C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools,REG32,f930d94b,2025-08-25 00:00:00,,
A: Microsoft Corporation,Universal CRT Redistributable,10.0.26624,,REG32,{0460C87B-7F4C-3170-FAC9-B7A6AE5CE4E9},2025-08-25 00:00:00,,H
A: Python Software Foundation,Python 3.12.5 Core Interpreter (64-bit),3.12.5150.0,,REG64,{B2ACF787-C0C6-4049-B5E0-728FDE281A0C},2024-08-27 00:00:00,,H
A: Eclipse Adoptium,Eclipse Temurin JDK with Hotspot 25.0.2+10 (x64),25.0.2.10,C:\Program Files\Eclipse Adoptium\jdk-25.0.2.10-hotspot\,REG64,{F3B607D4-0222-4C67-B992-E3B9C0EBECDA},2026-03-06 00:00:00,,
A: HCL Technologies Ltd.,BigFix Client,11.0.6.137,C:\Program Files (x86)\BigFix Enterprise\BES Client\,REG32,{A4C3F5AB-EBEF-473B-8DAF-8F518C95569C},2026-07-11 00:00:00,,
A: Microsoft Corporation,Microsoft Windows 11 25H2 Enterprise,10.0.26200.9711 (25H2),C:\WINDOWS,SPECIAL,*,2024-04-01 00:00:00,,
A: ,Microsoft Windows Application Compatibility Fix Database,,,REG64,{22221111-1111-1111-1111-111111111111}.sdb,,,
A: Microsoft Corporation,Microsoft Visual Studio Installer,3.14.2084.208,"""C:\Program Files (x86)\Microsoft Visual Studio\Installer""",REG64,{6F320B93-EE3C-4826-85E0-ADF79F8D4C61},2025-08-25 00:00:00,,
I: sqlite row
```

Read the excerpt for its edge cases: a quoted vendor containing a comma, a quoted path with
doubled quotes, an empty vendor and version, the `SPECIAL` operating-system row, and `H` rows
for the MSI components that sit behind a visible product. Add `WHERE flags = ''` to get roughly
what "Apps & features" shows.

### 8. Per-user installs

```text
rows of statements "SELECT vendor, name, version, path, source_type, source_id, install_date, user, flags FROM api_package_data WHERE user <> ''" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

Excerpt - 10 of the 23 rows returned:

```text
A: Google\Chrome,Gmail,1.0,,REG64,12e4d1fe6889a246b1c0f3a6ea0a3a4a,2025-12-18 00:00:00,DOMAINNAME/USER.NAME,
A: Google\Chrome,Chrome Remote Desktop,1.0,,REG64,b9ddd952020b81f7f8052b00fe998f10,2025-07-31 00:00:00,DOMAINNAME/USER.NAME,
A: Obsidian,Obsidian,1.8.7,,REG64,bd400747-f0c1-5638-a859-982036102edf,,DOMAINNAME/USER.NAME,
A: BurntSushi,RipGrep MSVC,15.1.0,C:\Users\USER.NAME\AppData\Local\Microsoft\WinGet\Packages\BurntSushi.ripgrep.MSVC_Microsoft.Winget.Source_8wekyb3d8bbwe,REG64,BurntSushi.ripgrep.MSVC_Microsoft.Winget.Source_8wekyb3d8bbwe,2026-06-19 00:00:00,DOMAINNAME/USER.NAME,
A: Google LLC,Google Cloud SDK,,"""C:\Users\USER.NAME\AppData\Local\Google\Cloud SDK""",REG64,Google Cloud SDK,,DOMAINNAME/USER.NAME,
A: Python Software Foundation,Python 3.14.7,3.14-64,C:\Users\USER.NAME\AppData\Local\Python\pythoncore-3.14-64,REG64,pymanager-pythoncore-3.14-64,2026-11-01 00:00:00,DOMAINNAME/USER.NAME,
A: ,Rustup: the Rust toolchain installer,1.28.2,,REG64,Rustup,,DOMAINNAME/USER.NAME,
A: "Zoom Video Communications, Inc.",Zoom,5.17.5 (31030),C:\Users\USER.NAME\AppData\Roaming\Zoom\bin,REG64,ZoomUMX,,DOMAINNAME/USER.NAME,
A: Python Software Foundation,Python 3.12.5 (64-bit),3.12.5150.0,,REG64,{65f0caff-14d5-41c8-bfcc-cf071c618bc3},,DOMAINNAME/USER.NAME,
A: Microsoft Corporation,Microsoft Visual Studio Code (User),1.147.0,C:\Users\USER.NAME\AppData\Local\Programs\Microsoft VS Code\,REG64,{771FD6B0-FA20-440A-A002-3B3BAC16DC50}_is1,2026-11-18 00:00:00,DOMAINNAME/USER.NAME,
I: sqlite row
```

Per-user installs live in each user's registry hive, which is the reason to read them from the
Scanner cache: content running as the client's own account does not otherwise see them without
walking every profile. The `user` column carries account names, so treat a property that
reports it as personal data.

### 9. One readable line per package (Analysis property)

```text
(column 0 of it as string & " | " & column 1 of it as string & " | " & column 2 of it as string) of rows of statements "SELECT name, version, user FROM api_package_data WHERE name LIKE 'Python 3.1%25' AND flags = '' ORDER BY name" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: Python 3.10.7 (64-bit) | 3.10.7150.0 | DOMAINNAME/USER.NAME
A: Python 3.12.5 (64-bit) | 3.12.5150.0 | DOMAINNAME/USER.NAME
A: Python 3.14.7 | 3.14-64 | DOMAINNAME/USER.NAME
A: Python 3.15.2 | 3.15-64 | DOMAINNAME/USER.NAME
I: string
```

### 10. Is a package present? (Fixlet relevance)

```text
exists rows of statements "SELECT 1 FROM api_package_data WHERE name LIKE '%25Temurin%25' LIMIT 1" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: True
I: boolean
```

### Version casts

`version` is text and is sometimes empty or not a version at all. Casting the column blindly
fails part-way through the result list *(verified)*:

```text
(column 0 of it as string as version) of rows of statements "SELECT version FROM api_package_data WHERE user <> ''" of sqlite databases ...
A: 1.0
...
A: 15.1.0
E: Singular expression refers to nonexistent object.
```

The row that failed has an empty `version`. Exclude those in SQL (`AND version <> ''`), narrow
the query to the one product whose version format you know, and compare with
`as string as version` only then. For a file-backed product, prefer example 3: the file's own
version resource is more reliable than the registry's display string.

## How fresh is the cache?

A Scanner row is a cached observation. Report its age next to anything derived from it, for the
reasons in [scan-toolkit.md](scan-toolkit.md) "Freshness".

```text
rows of statements "SELECT status, updated_at FROM api_fsmon_task_status" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: OK,2026-11-24 13:33:47.821
I: sqlite row
```

```text
rows of statements "SELECT scan_iteration, count_dirs, count_files, duration, db_size_bytes, updated_at FROM api_fsmon_scan_stats ORDER BY scan_iteration DESC LIMIT 5" of sqlite databases of files "bf-scanner.db" of folders "db" of folders "scanner" of folders "tools" of storage folders of client
```

```text
A: 1320,194310,1385000,00:00:00,312508416,2026-11-24 13:33:48.077
A: 1319,194328,1385507,00:00:00,312508416,2026-11-24 09:33:47.876
A: 1318,194327,1385503,00:00:00,312508416,2026-11-24 05:33:47.900
A: 1317,194326,1385514,00:00:00,312508416,2026-11-24 01:33:47.970
A: 1316,194322,1385477,00:00:00,312508416,2026-11-23 21:33:47.841
I: sqlite row
```

- On the test machine iterations were four hours apart. That is this endpoint's configuration,
  not a documented default.
- `duration` read `00:00:00` on every row here; do not rely on it as a measure of scan cost.
- The documentation states UTC for `api_package_data.updated_at`. It does not state the zone for
  the `api_fsmon_*` timestamps; confirm before comparing them with `now`.
- Individual `api_fsmon_file_info` rows carry their own `updated_at`, and on the test machine
  those were days older than the latest iteration. The latest scan time is not the age of every
  row.

## Access on Windows

By default the Scanner database can only be opened from an elevated session. Content evaluated
by the BigFix client is unaffected, because the client runs as LocalSystem. The restriction
matters when *you* author and test relevance with qna or the Fixlet Debugger as an ordinary
user: the query finds nothing, or qna cannot be started from the client folder at all.

Either test from an elevated session, or on a lab machine grant your account access to the
client folder, for example:

```text
cacls "C:\Program Files (x86)\BigFix Enterprise\BES Client" /T /E /G DOMAIN\user.name:F
```

That grants full control of the BigFix client's folder to a standard user, which removes a
protection the client relies on. Do it on a test endpoint only, and never ship it in content.

## What a Scanner result claims

- **Presence at last scan, not presence now.** Confirm with `files (it)` (example 3) before
  acting on a file row.
- **Scan scope is the Scanner's configuration.** A path that is not in the database may be
  excluded from scanning rather than absent. This reference does not cover how scope is set.
- **Package rows are what the installer registered.** Names and versions are display strings;
  hidden (`H`) rows are components, not products.
- **Lead every piece of content with the existence check**, so an endpoint without Scanner data
  is "not applicable" rather than indistinguishable from "clean".

## Not verified here

- Linux and macOS: the database location through `storage folders of client`, the contents of
  `source_type` / `source_id`, and file access requirements.
- Behaviour while the Scanner is writing (the database runs with a write-ahead log beside it).
- The error a non-elevated Windows session receives when it reaches the file but cannot open it.
- The undocumented `api_*` views.
