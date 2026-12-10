#!/usr/bin/env python3
"""Validate BigFix BES XML files (.bes) against BES.xsd and run light lint checks.

Usage:
    python validate_bes.py [--schema PATH] [--no-lint] [--strict] [--quiet] PATH [PATH ...]

PATH may be a .bes/.xml file, a glob, or a directory (searched recursively for *.bes).
Exit codes: 0 = all files valid, 1 = at least one file failed, 2 = usage or schema error.

Schema validation is authoritative. Lint findings are advisory warnings unless --strict
is given, in which case warnings also fail the run.

Dependency: lxml (pip install lxml). The script never contacts a BigFix server.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    from lxml import etree
except ImportError:  # pragma: no cover - environment dependent
    sys.stderr.write("validate_bes.py requires lxml: pip install lxml\n")
    sys.exit(2)

DEFAULT_SCHEMA = Path(__file__).resolve().parent.parent / "schemas" / "BES.xsd"

# ActionScript MIME types this linter knows how to read. Others exist (for example the
# console's AppleScript and PowerShell script types); they are reported, not failed.
KNOWN_ACTIONSCRIPT_MIME = {
    "application/x-Fixlet-Windows-Shell",  # BigFix ActionScript (default, all platforms)
    "application/x-sh",  # Unix/Linux/macOS shell script
}

# First word of each ActionScript command (lower-case). Only used to flag likely typos.
ACTIONSCRIPT_COMMANDS = {
    "action", "add", "administrator", "appendfile", "archive", "begin", "collect",
    "continue", "copy", "createfile", "delete", "dos", "download", "else", "elseif",
    "end", "endif", "execute", "exit", "extract", "folder", "if", "move", "notify",
    "override", "parameter", "pause", "prefetch", "regdelete", "regdelete64", "regset",
    "regset64", "relay", "restart", "run", "runas", "rundetached", "runhidden", "script",
    "setting", "shutdown", "utility", "wait", "waitas", "waitdetached", "waithidden", "wow64",
}

# Commands allowed before downloads without breaking the "downloads first" rule.
PRE_DOWNLOAD_OK = {"parameter", "begin", "add", "collect", "end", "prefetch", "download"}


@dataclass
class Report:
    path: Path
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_schema(schema_path: Path) -> etree.XMLSchema:
    try:
        return etree.XMLSchema(etree.parse(str(schema_path)))
    except (OSError, etree.XMLSchemaParseError, etree.XMLSyntaxError) as exc:
        sys.stderr.write(f"cannot load schema {schema_path}: {exc}\n")
        sys.exit(2)


def balanced(text: str, open_ch: str, close_ch: str) -> bool:
    """True when open/close characters balance, ignoring content inside "..." literals."""
    depth = 0
    in_str = False
    for ch in text:
        if ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth < 0:
                    return False
    return depth == 0


def lint_relevance(text: str, where: str, report: Report) -> None:
    stripped = (text or "").strip()
    if not stripped:
        report.warnings.append(f"{where}: empty relevance")
        return
    if not balanced(stripped, "(", ")"):
        report.warnings.append(f"{where}: unbalanced parentheses in relevance")
    if stripped.count('"') % 2:
        report.warnings.append(f"{where}: odd number of double quotes (use %22 for a quote inside a string)")
    if re.search(r"\b(TRUE|FALSE|AND|OR|NOT)\b", stripped):
        report.warnings.append(f"{where}: relevance keywords are conventionally lower-case")
    if elements_whose_misbinding(stripped):
        report.warnings.append(
            f"{where}: `elements of <expr> whose (...)` filters <expr>, not the elements; write "
            "`elements whose (...) of <expr>` or `(elements of <expr>) whose (...)`")


STR = re.compile(r'"[^"]*"')
STOP = re.compile(r"(?:and|or|then|else)\b|[=<>;,]")
WORD = re.compile(r"[A-Za-z0-9_]")


def elements_whose_misbinding(text):
    """Offsets of `elements of <expr> whose (...)` where the whose filters <expr>, not the elements.

    `A of B whose (f)` is `A of (B whose (f))`: the filter runs against B. For a JSON array that
    means the filter sees the array's paths, not its elements, and the expression is silently
    false or errors. Write `elements whose (f) of B`, or `(elements of B) whose (f)`.
    """
    s = STR.sub(lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text or "")
    hits = []
    for m in re.finditer(r"\belements\s+of\b", s):
        depth, i = 0, m.end()
        while i < len(s):
            c = s[i]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth < 0:
                    break
            elif depth == 0 and (i == 0 or not WORD.match(s[i - 1])):
                if re.match(r"whose\b", s[i:]):
                    hits.append(m.start())
                    break
                if STOP.match(s[i:]):
                    break
            elif depth == 0 and c in "=<>;,":
                break
            i += 1
    return hits


PARAM_ASSIGN = re.compile(r'^parameter\s+"([^"]+)"\s*=', re.IGNORECASE)
CREATEFILE = re.compile(r"^(?:__)?(?:createfile|appendfile)\s+until\s+(\S+)", re.IGNORECASE)


def find_parameter_redefinitions(text: str) -> list[tuple[str, int, int]]:
    """Return (name, first_line, second_line) for every `parameter "name" = ...` that can run
    twice in one execution.

    A parameter name can be defined only once on the executed code path; the second assignment
    fails on the client with `Command failed (parameter add exists)`. Two assignments are safe
    only when they sit in different branches of the same if / elseif / else / endif chain.
    createfile / appendfile bodies are skipped: their text is data, not script.
    """
    stack: list[tuple[int, int]] = []   # (if-block id, branch index) of the enclosing blocks
    next_id = 0
    seen: dict[str, list[tuple[tuple[tuple[int, int], ...], int]]] = {}
    found: list[tuple[str, int, int]] = []
    terminator = None
    for n, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if terminator is not None:
            if line == terminator:
                terminator = None
            continue
        if not line or line.startswith("//"):
            continue
        m = CREATEFILE.match(line)
        if m:
            terminator = m.group(1)
            continue
        word = line.split(None, 1)[0].lower()
        if word == "if":
            next_id += 1
            stack.append((next_id, 0))
        elif word in {"elseif", "else"} and stack:
            block, branch = stack.pop()
            stack.append((block, branch + 1))
        elif word == "endif" and stack:
            stack.pop()
        else:
            m = PARAM_ASSIGN.match(line)
            if m:
                name, path = m.group(1), tuple(stack)
                for other, other_line in seen.get(name, []):
                    here = dict(path)
                    exclusive = any(block in here and here[block] != branch for block, branch in other)
                    if not exclusive:
                        found.append((name, other_line, n))
                        break
                seen.setdefault(name, []).append((path, n))
    return found


def lint_actionscript(text: str, where: str, report: Report) -> None:
    lines = (text or "").splitlines()
    if not any(line.strip() for line in lines):
        report.warnings.append(f"{where}: empty ActionScript")
        return
    code = "\n".join(l for l in lines if not l.strip().startswith("//"))
    if elements_whose_misbinding(code):
        report.warnings.append(
            f"{where}: `elements of <expr> whose (...)` filters <expr>, not the elements; write "
            "`elements whose (...) of <expr>` or `(elements of <expr>) whose (...)`")
    for name, first, second in find_parameter_redefinitions(text):
        report.warnings.append(
            f'{where} line {second}: parameter "{name}" is already defined on line {first}; a parameter '
            "can be defined only once on the executed path, and a second assignment fails with "
            '"Command failed (parameter add exists)". Define it once, inside if/else/endif, or use a new name')
    seen_executable = False
    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        # Substitution braces must balance per line; "{{" is a literal brace.
        if not balanced(line.replace("{{", "").replace("}}", ""), "{", "}"):
            report.warnings.append(f"{where} line {n}: unbalanced {{ }} substitution braces")
        word = line.split(None, 1)[0].lower()
        lower = line.lower()
        if word not in ACTIONSCRIPT_COMMANDS and not line.startswith("{"):
            report.warnings.append(f"{where} line {n}: '{word}' is not a known ActionScript command")
        if word in {"prefetch", "download"} and seen_executable and " now" not in lower:
            report.warnings.append(f"{where} line {n}: '{word}' must come before other executable commands")
        if word == "prefetch":
            for key in ("sha1:", "size:"):
                if key not in lower:
                    report.warnings.append(f"{where} line {n}: prefetch without {key}")
            if "sha256:" not in lower:
                report.warnings.append(f"{where} line {n}: prefetch without sha256: (required when SHA-256 download enforcement is on)")
        if word == "add" and "prefetch item" in lower and "nohash" not in lower:
            for key in ("sha1=", "size=", "url="):
                if key not in lower:
                    report.warnings.append(f"{where} line {n}: add prefetch item without {key}")
            if "sha256=" not in lower:
                report.warnings.append(f"{where} line {n}: add prefetch item without sha256=")
        if word in {"wait", "run", "waithidden", "runhidden"} and '"' not in line:
            target = line.split(None, 1)[1] if " " in line else ""
            if re.search(r"[A-Za-z]:\\[^\s]*\s[^/\s-][^\s]*\\", target):
                report.warnings.append(f"{where} line {n}: executable path containing spaces should be quoted")
        if word == "action":
            if "parameter query" not in lower and "uses wow64" not in lower:
                seen_executable = True
        elif word not in PRE_DOWNLOAD_OK:
            seen_executable = True


def lint_document(root: etree._Element, report: Report) -> None:
    for obj in root:
        tag = obj.tag
        title = (obj.findtext("Title") or "").strip()
        where = f"{tag} '{title or '?'}'"
        for i, rel in enumerate(obj.findall("Relevance"), 1):
            lint_relevance(rel.text or "", f"{where} Relevance[{i}]", report)
        for action in obj.findall("DefaultAction") + obj.findall("Action"):
            aid = action.get("ID", "?")
            script = action.find("ActionScript")
            if script is not None:
                mime = script.get("MIMEType", "application/x-Fixlet-Windows-Shell")
                if mime not in KNOWN_ACTIONSCRIPT_MIME:
                    report.warnings.append(f"{where} {aid}: unusual ActionScript MIMEType '{mime}'")
                if mime == "application/x-Fixlet-Windows-Shell":
                    lint_actionscript(script.text or "", f"{where} {aid} ActionScript", report)
            crit = action.find("SuccessCriteria")
            if crit is not None and crit.get("Option") == "CustomRelevance":
                lint_relevance(crit.text or "", f"{where} {aid} SuccessCriteria", report)
            if tag == "Fixlet" and crit is not None and crit.get("Option") == "RunToCompletion":
                report.warnings.append(f"{where} {aid}: Fixlets normally use SuccessCriteria OriginalRelevance so the fix is verified")
        if tag == "Analysis":
            ids: dict[str, str] = {}
            names: dict[str, str] = {}
            for prop in obj.findall("Property"):
                pid, name = prop.get("ID", ""), prop.get("Name", "")
                if pid in ids:
                    report.warnings.append(f"{where}: duplicate Property ID {pid} ('{ids[pid]}' and '{name}')")
                if name in names:
                    report.warnings.append(f"{where}: duplicate Property Name '{name}'")
                ids[pid], names[name] = name, pid
                lint_relevance(prop.text or "", f"{where} Property '{name}'", report)
        if tag in {"Fixlet", "Task"} and obj.find("DefaultAction") is None and obj.find("Action") is None:
            report.warnings.append(f"{where}: no DefaultAction or Action (fine for audit-only content)")


def validate_file(path: Path, schema: etree.XMLSchema, lint: bool) -> Report:
    report = Report(path)
    try:
        # resolve_entities=False and no network: .bes files are untrusted input.
        parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
        tree = etree.parse(str(path), parser)
    except (OSError, etree.XMLSyntaxError) as exc:
        report.errors.append(f"XML parse error: {exc}")
        return report
    if not schema.validate(tree):
        for err in schema.error_log:
            report.errors.append(f"line {err.line}: {err.message}")
    if lint:
        lint_document(tree.getroot(), report)
    return report


def collect_paths(args: list[str]) -> list[Path]:
    paths: list[Path] = []
    for arg in args:
        p = Path(arg)
        if p.is_dir():
            paths.extend(sorted(p.rglob("*.bes")))
        elif p.exists():
            paths.append(p)
        else:
            matches = sorted(Path().glob(arg))
            if not matches:
                sys.stderr.write(f"no such file: {arg}\n")
            paths.extend(matches)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", help=".bes files, globs, or directories")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help=f"path to BES.xsd (default: {DEFAULT_SCHEMA})")
    parser.add_argument("--no-lint", action="store_true", help="schema validation only")
    parser.add_argument("--strict", action="store_true", help="treat lint warnings as failures")
    parser.add_argument("--quiet", action="store_true", help="print only failures")
    ns = parser.parse_args(argv)

    schema = load_schema(ns.schema)
    paths = collect_paths(ns.paths)
    if not paths:
        sys.stderr.write("nothing to validate\n")
        return 2

    failed = 0
    for path in paths:
        report = validate_file(path, schema, lint=not ns.no_lint)
        bad = not report.ok or (ns.strict and bool(report.warnings))
        if bad:
            failed += 1
        if bad or not ns.quiet:
            print(f"{'FAIL' if bad else 'OK  '} {path}")
            for msg in report.errors:
                print(f"    ERROR   {msg}")
            for msg in report.warnings:
                print(f"    WARNING {msg}")
    total = len(paths)
    if not ns.quiet or failed:
        print(f"{total - failed}/{total} file(s) valid against {ns.schema.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
