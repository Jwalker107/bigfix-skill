#!/usr/bin/env python3
"""Validate BigFix Console Dashboard / Wizard (.ojo) files.

Two passes:

1. Schema validation against ``schemas/BESOJO.xsd`` (Console 11.0.7.61).
2. Lint rules drawn from ``reference/gotchas.md`` - the failures that produce no
   error message in the Console.

Exit codes:  0 all files valid (warnings allowed) - 1 a file failed - 2 bad usage.
With ``--strict`` a warning also fails the run.

Requires lxml (``pip install -r requirements.txt``).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    from lxml import etree
except ImportError:  # pragma: no cover
    sys.stderr.write(
        "error: lxml is required.  pip install -r requirements.txt\n"
    )
    raise SystemExit(2)


SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "BESOJO.xsd"

# Element ids the Console injects via InsertUtilityDiv(); reusing one silently
# breaks the API that owns it.  TheDataStore and finishClicked are excluded:
# a page is meant to define those.
PREDEFINED_IDS = {
    "TheUtilityScripts",
    "BrowseData", "ButtonBrowse", "theBrowseExtension", "theBrowseFilters",
    "theBrowseForFolderFlag", "theBrowseInitialPath", "theBrowseFileMustExistFlag",
    "theBrowsePathMustExistFlag", "theBrowseNoValidateFlag", "theBrowseHideReadOnlyFlag",
    "theBrowseOverwritePromptFlag", "theBrowseCreatePromptFlag",
    "theBrowseNoReadOnlyReturnFlag", "theBrowseNoTestFileCreateFlag",
    "theBrowseAllowMultiSelectFlag", "theBrowseResultCancelFlag", "theBrowseResultFullPath",
    "LoadPresentationData", "ButtonLoadPresentation", "thePresentationPath",
    "thePresentationResult",
    "RegisterRefreshHandlerData", "ButtonRegisterRefreshHandler",
    "theRegisterRefreshElementID", "theRegisterRefreshSignalName",
    "ScratchFileOpsData", "ButtonScratchFileOps", "theScratchFileOperation",
    "theScratchFileInputPath", "theScratchFileOutputPath", "theScratchFileRecurseFlag",
    "theScratchFileResult",
    "StopActionData", "ButtonStopAction", "theStopActionIDList",
    "theStopActionSuccessFlag", "theSuppressWarningsFlag",
    "ActivateAnalysisData", "ButtonActivateAnalysis", "theActivateAnalysisIDList",
    "theActivateAnalysisDeactivateFlag", "theActivateAnalysisReactivateFlag",
    "theActivateAnalysisSuccessFlag",
    "ConnectionInfoData", "GetConnectionInfo", "theConnectionInfoCurrentDSN",
    "theConnectionInfoCurrentUser",
}

# Console API function names a page must not shadow with its own global.
CONSOLE_FUNCTIONS = {
    "EvaluateRelevance", "Relevance", "RegisterRelevance", "InsertUtilityDiv",
    "ImportXML", "ImportXMLToSite", "EditFixlet", "DeleteFixlet", "DeleteFixlets",
    "DeleteProperty", "DeleteProperties", "CreateCustomSite", "SyncBaseline",
    "TakeFixletAction", "TakeSecureFixletAction", "TakeFixletActionOnComputers",
    "TakeSecureFixletActionOnComputers", "StopAction", "StopActions",
    "MakeIDListFromArray", "ActivateAnalysis", "ActivateAnalyses",
    "DeactivateAnalysis", "DeactivateAnalyses", "ReactivateAnalysis",
    "ReactivateAnalyses", "BESFixletID", "BESFixletIDToString",
    "StoreVariable", "StorePrivateVariable", "StoreSharedVariable",
    "DeleteVariable", "DeletePrivateVariable", "DeleteSharedVariable",
    "RegisterRefreshHandler", "ManualRefresh", "ManualRefreshAll",
    "GetScratchRootPath", "MakeFolder", "WriteFile", "CopyFile", "CopyFolder",
    "MoveFile", "DeleteFile", "DeleteAllFiles", "DeleteFolder", "DeleteTree",
    "MakeArchive", "GetFileSHA1", "GetFileSize", "CalculateFileInfo",
    "CompleteHashSet", "UploadFile", "UploadFileWithName", "DownloadFile",
    "DownloadFileWithSHA1", "ArchiveAndUploadFile", "ArchiveAndUploadFile2",
    "AddFileToMailbox", "AddFileToSite", "BrowseForFile", "BrowseForFolder",
    "DoBrowseDialogWithFlags", "LoadPresentation", "OpenComputerGroup",
    "OpenVisualization", "OpenFindDialog", "AddGlobalFilter",
    "ClearAllGlobalFilters", "ClearGlobalFilterOfType", "SendWakeOnLANRequest",
    "EnableWakeOnLAN", "GetCurrentDSN", "GetCurrentUser", "ColorizeRelevance",
}

# ES6+ constructs the IE11 host does not support.
ES6_PATTERNS = [
    (re.compile(r"(?<![\w.$])let\s+[A-Za-z_$]"), "'let' (ES6)"),
    (re.compile(r"(?<![\w.$])const\s+[A-Za-z_$]"), "'const' (ES6)"),
    (re.compile(r"=>"), "arrow function (ES6)"),
    (re.compile(r"`"), "template literal backtick (ES6)"),
    (re.compile(r"(?<![\w.$])class\s+[A-Za-z_$]\w*\s*(?:extends\s+\w+\s*)?\{"), "'class' (ES6)"),
    (re.compile(r"(?<![\w.$])new\s+Promise\b"), "Promise (ES6)"),
    (re.compile(r"\.includes\s*\("), "Array/String.includes (ES6) - use indexOf"),
    (re.compile(r"(?<![\w.$])Object\.assign\s*\("), "Object.assign (ES6)"),
    (re.compile(r"\.\.\."), "spread/rest (ES6)"),
    (re.compile(r"(?<![\w.$])function\s*\*"), "generator function (ES6)"),
]

SCRIPT_BLOCK = re.compile(r"<script\b[^>]*>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
ID_ATTR = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
FUNC_DECL = re.compile(r"(?<![\w.$])function\s+([A-Za-z_$][\w$]*)\s*\(")
JS_STRING = re.compile(r"""(?<!\\)(?:"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)')""")


class Report:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    @property
    def ok(self) -> bool:
        return not self.errors

    def emit(self) -> None:
        status = "OK  " if self.ok else "FAIL"
        print(f"{status} {self.path}")
        for msg in self.errors:
            print(f"    ERROR   {msg}")
        for msg in self.warnings:
            print(f"    WARNING {msg}")


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


CDATA_SECTION = re.compile(r"<!\[CDATA\[.*?\]\]>", re.DOTALL)
XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def blank_out(text: str, pattern: re.Pattern[str]) -> str:
    """Replace every match with spaces and newlines of the same shape.

    Offsets and line numbers in the result still line up with the original, so a
    match found afterwards can be reported against the real source position.
    """

    def repl(m: re.Match[str]) -> str:
        return "".join("\n" if c == "\n" else " " for c in m.group(0))

    return pattern.sub(repl, text)


# Order matters: a quote inside a comment must not open a string, and a comment
# marker inside a string must not open a comment.
JS_NOISE = re.compile(
    r"""
      /\*.*?\*/                      # block comment
    | //[^\n]*                       # line comment
    | "(?:[^"\\\n]|\\.)*"            # double-quoted string
    | '(?:[^'\\\n]|\\.)*'            # single-quoted string
    """,
    re.DOTALL | re.VERBOSE,
)


def strip_js_noise(script: str) -> str:
    """Blank out comments and string literals so syntax checks see only code."""
    return blank_out(script, JS_NOISE)


def validate_schema(path: Path, schema: etree.XMLSchema, rep: Report) -> etree._ElementTree | None:
    try:
        tree = etree.parse(str(path))
    except etree.XMLSyntaxError as exc:
        rep.error(f"XML parse error: {exc}")
        return None
    if not schema.validate(tree):
        for entry in schema.error_log:
            rep.error(f"schema line {entry.line}: {entry.message}")
    return tree


def lint_structure(tree: etree._ElementTree, rep: Report) -> None:
    root = tree.getroot()
    wizard = root.find("Wizard")
    if wizard is None:
        rep.error("no <Wizard> element")
        return

    default_page = wizard.findtext("DefaultPage")
    pages = wizard.findall("Page")
    names = [p.get("Name") for p in pages]

    if default_page is None:
        rep.error("<DefaultPage> is required")
    elif default_page not in names:
        rep.error(
            f"<DefaultPage>{default_page}</DefaultPage> does not match any "
            f"<Page Name=...>: {', '.join(n or '(unnamed)' for n in names)}"
        )

    for i, page in enumerate(pages, 1):
        label = page.get("Name") or f"#{i}"
        if not page.get("Name"):
            rep.error(f"page {label}: missing Name attribute")
        if page.get("DocType") != "HTML5":
            rep.warn(
                f'page {label}: DocType is {page.get("DocType")!r}, expected "HTML5" - '
                "the Console will render in a legacy IE document mode"
            )
        head = page.findtext("Head") or ""
        if "X-UA-Compatible" not in head:
            rep.warn(
                f"page {label}: no <meta http-equiv=\"X-UA-Compatible\" content=\"IE=11\"> "
                "in <Head> - needed together with DocType for documentMode 11"
            )
        elif not re.search(
            r"IE\s*=\s*(?:11|edge)", head, re.IGNORECASE
        ):
            rep.warn(f"page {label}: X-UA-Compatible present but not IE=11")

        if page.find("HTML") is None and not page.get("Src"):
            rep.error(f"page {label}: neither an <HTML> body nor a Src attribute")

    uihooks = wizard.find("UIHooks")
    if uihooks is not None:
        menu = uihooks.get("Menu") or ""
        if "Wizards" in menu and "&" not in menu and not menu.startswith("("):
            rep.warn(
                'UIHooks Menu contains "Wizards" without an accelerator - the built-in '
                'menu is "Wi&zards"; an inconsistent accelerator creates a second menu'
            )
        if uihooks.get("LaunchType") not in (None, "Dialog", "Document"):
            rep.error(f'UIHooks LaunchType={uihooks.get("LaunchType")!r} is not Dialog or Document')


def lint_body(body: str, label: str, rep: Report, base_line: int = 1) -> None:
    """Lint one page's HTML body (the CDATA text, already unescaped by the parser).

    ``base_line`` is the file line the body starts on, so positions are reported
    against the real file rather than against the body.
    """

    def at(index: int) -> int:
        return base_line + line_of(body, index) - 1

    if "InsertUtilityDiv" not in body:
        rep.warn(
            f"{label}: InsertUtilityDiv() is never called - the file, browse, refresh and "
            "action APIs will not work"
        )

    for match in SCRIPT_BLOCK.finditer(body):
        script = match.group(1)
        base = match.start(1)
        # Comments and string literals blanked out, so prose and sample text in
        # them cannot look like ES6 syntax or a function declaration.
        code = strip_js_noise(script)

        for pattern, what in ES6_PATTERNS:
            m = pattern.search(code)
            if m:
                rep.warn(
                    f"{label} line {at(base + m.start())}: {what} - "
                    "the Console host is the IE11 engine, write ES5"
                )

        for m in FUNC_DECL.finditer(code):
            name = m.group(1)
            if name in CONSOLE_FUNCTIONS:
                rep.error(
                    f"{label} line {at(base + m.start())}: defines a global "
                    f"function named {name!r}, which shadows a Console API function"
                )

        # A literal PI opener or closing script tag inside a JS string literal.
        # Comments are blanked first so a commented-out example is not flagged.
        no_comments = blank_out(script, re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL))
        for m in JS_STRING.finditer(no_comments):
            text = m.group(1) if m.group(1) is not None else m.group(2)
            if not text:
                continue
            where = at(base + m.start())
            if re.search(r"<\?\s*(?:relevance|BeginRefreshRelevance|EndRefreshRelevance|jxlat|hxlat)",
                         text, re.IGNORECASE):
                rep.warn(
                    f"{label} line {where}: a processing instruction inside a JS string is "
                    'substituted by the Console at load; split it ("<" + "?Relevance ...") '
                    "if the characters themselves were intended"
                )
            if re.search(r"</script", text, re.IGNORECASE):
                rep.error(
                    f"{label} line {where}: a literal '</script>' inside a JS string ends the "
                    'script block; split it as "<" + "/script>"'
                )

        # A literal </script> inside a JS string ends the block early, so the string
        # is left open at the end of what the parser treated as script. That dangling
        # quote is the detectable symptom - the text after it is not script at all,
        # which is why no other rule here would ever see it.
        tail = code.rstrip().split("\n")[-1] if code.strip() else ""
        for quote in ('"', "'"):
            if tail.count(quote) % 2 == 1:
                rep.error(
                    f"{label} line {at(base + len(code.rstrip()) - len(tail))}: the script "
                    f"block ends with an unterminated {quote} string. A literal '</script>' "
                    "inside a JS string ends the block early; split it as \"<\" + \"/script>\""
                )
                break

        if re.search(r"typeof\s+window\.external\.\w+\s*===?\s*[\"']function[\"']", script):
            rep.warn(
                f"{label}: typeof on a host method can return \"unknown\" in IE - "
                'test !== "undefined" rather than === "function"'
            )

    # Element ids that collide with the Console's own.
    # Scanned over the whole body, not per script block: a literal </script> earlier in
    # the page truncates a block, so a later offence can fall outside every block.
    no_html_comments = blank_out(body, XML_COMMENT)
    m = re.search(r"OpenComputerGroup\s*\(\s*new\s+Array\s*\(", no_html_comments)
    if m:
        rep.error(
            f"{label} line {at(m.start())}: OpenComputerGroup(new Array(' + ids + ')) built "
            'into a string raises "Out of Memory" on a large deployment - pass the array '
            "variable instead"
        )

    # Ignore ids written inside HTML comments or script blocks: only real markup counts.
    markup = blank_out(no_html_comments, SCRIPT_BLOCK)
    for m in ID_ATTR.finditer(markup):
        name = m.group(1)
        if name in PREDEFINED_IDS:
            rep.error(
                f"{label} line {at(m.start())}: element id {name!r} is injected "
                "by the Console - reusing it silently breaks that API"
            )

    # Refresh blocks: ids must pair up, and a bare block refreshes on everything.
    begins = re.findall(r"<\?BeginRefreshRelevance([^?]*)\?>", body, re.IGNORECASE)
    ends = re.findall(r"<\?EndRefreshRelevance([^?]*)\?>", body, re.IGNORECASE)
    if len(begins) != len(ends):
        rep.error(
            f"{label}: {len(begins)} <?BeginRefreshRelevance?> but {len(ends)} "
            "<?EndRefreshRelevance?>"
        )

    def ids_of(attrs: list[str]) -> list[str]:
        out = []
        for a in attrs:
            m = re.search(r"""\bid\s*=\s*["']([^"']*)["']""", a, re.IGNORECASE)
            out.append(m.group(1) if m else "__DRRSN")
        return out

    begin_ids, end_ids = ids_of(begins), ids_of(ends)
    if sorted(begin_ids) != sorted(end_ids):
        rep.error(
            f"{label}: refresh block ids do not pair up - begins {begin_ids}, ends {end_ids}"
        )
    if begin_ids.count("__DRRSN") > 1:
        rep.error(
            f"{label}: more than one unnamed refresh block - the default id __DRRSN would "
            "be duplicated; give each an id"
        )
    for attrs, bid in zip(begins, begin_ids):
        if not re.search(r"\b(Computers|ReportTimes|ExternalContent|CustomContent|Actions|"
                         r"ActionResults|FixletResults|PropertyResults|RefreshCycle|ManualRefresh)\s*=",
                         attrs, re.IGNORECASE):
            rep.warn(
                f"{label}: refresh block {bid!r} names no signals, so every console change "
                "triggers it with no minimum interval - a refresh storm on a large deployment"
            )


def lint_raw(raw: str, rep: Report) -> None:
    """Checks that need the file text rather than the parsed tree.

    CDATA sections and XML comments are blanked first: the page body legitimately
    contains lower-case ``<html>`` and ``<title>`` markup, and prose about the
    ``<Wizard>`` element is not a malformed tag.
    """
    outside = blank_out(blank_out(raw, CDATA_SECTION), XML_COMMENT)
    for m in re.finditer(r"<(page|html|head|title|uihooks|defaultpage|wizard|bes)\b", outside):
        rep.error(
            f"line {line_of(raw, m.start())}: <{m.group(1)}> is lower case - .ojo tag names "
            "are case sensitive"
        )


def validate_file(path: Path, schema: etree.XMLSchema) -> Report:
    rep = Report(path)
    raw = path.read_text(encoding="utf-8", errors="replace")
    lint_raw(raw, rep)

    tree = validate_schema(path, schema, rep)
    if tree is None:
        return rep

    lint_structure(tree, rep)

    wizard = tree.getroot().find("Wizard")
    if wizard is not None:
        for i, page in enumerate(wizard.findall("Page"), 1):
            label = f"page {page.get('Name') or f'#{i}'}"
            html_el = page.find("HTML")
            body = page.findtext("HTML")
            if body:
                # sourceline is the line of the <HTML> tag; the CDATA opener is on
                # it or just after, which is close enough to point an author at the
                # right place in the file.
                base = getattr(html_el, "sourceline", 1) or 1
                lint_body(body, label, rep, base)
    return rep


def collect(targets: list[str]) -> list[Path]:
    paths: list[Path] = []
    for target in targets:
        p = Path(target)
        if p.is_dir():
            paths.extend(sorted(p.rglob("*.ojo")))
        elif p.exists():
            paths.append(p)
        else:
            sys.stderr.write(f"warning: {target} does not exist\n")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("targets", nargs="+", help=".ojo files or directories to check")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = parser.parse_args(argv)

    if not SCHEMA_PATH.exists():
        sys.stderr.write(f"error: schema not found at {SCHEMA_PATH}\n")
        return 2
    schema = etree.XMLSchema(etree.parse(str(SCHEMA_PATH)))

    paths = collect(args.targets)
    if not paths:
        sys.stderr.write("error: no .ojo files to check\n")
        return 2

    failures = 0
    for path in paths:
        rep = validate_file(path, schema)
        rep.emit()
        if rep.errors or (args.strict and rep.warnings):
            failures += 1

    valid = len(paths) - failures
    print(f"{valid}/{len(paths)} file(s) valid against BESOJO.xsd"
          f"{' (strict)' if args.strict else ''}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
