# Regex examples (Fixlet Debugger `.qna`)

Runnable regex examples, one folder per BigFix regex inspector family. Read
[`../../reference/regex.md`](../../reference/regex.md) first - it explains which family applies
and why the answers differ.

| Folder | Inspectors | Clients |
| --- | --- | --- |
| `POSIX_BigFix_old-regex/` | `regex`, `case insensitive regex` | all (8.0+) |
| `POSIX_BigFix_new-posix-regex/` | `posix regex` | 11.0.3+ |
| `PERL_BigFix_new-perl-regex/` | `perl regex`, `case insensitive perl regex` | Windows 10.0.8+, UNIX 11.0.0+ |

In each folder:

- `examples.qna` - cases whose answer is the same on macOS, Linux and Windows.
- `examples_macos.qna`, `examples_linux.qna`, `examples_windows.qna` - the same questions for
  the cases that **differ** by OS, each holding that OS's real answer. Read them side by side.

Each `Q:` opens with a relevance comment (`/* ... */`) saying what the case shows. `A:` is the
answer and `E:` is the error qna returned. Open a file in the Fixlet Debugger, or re-evaluate a
single `Q:` with the commands in `reference/regex.md` section 12.

## Provenance

Vendored unchanged from
[jgstew/bigfix-content `relevance/RegEx`](https://github.com/jgstew/bigfix-content/tree/main/relevance/RegEx).
Every answer is real qna output: 11.0.7.61 for the recorded answers, evaluated 2026-12-07 with
[bigfix-remote-client-relevance](https://github.com/jgstew/bigfix-remote-client-relevance)
against macOS (arm64 and x86_64), Debian 12 and Windows. Those runs were not reproduced when
the files were vendored. If an answer changes on a newer client, update both the `.qna` file
and `reference/regex.md`.
