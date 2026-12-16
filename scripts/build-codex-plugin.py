#!/usr/bin/env python3
"""Build this checkout's local Codex marketplace or private ChatGPT skill ZIP."""

import argparse
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def copy_files(files, package):
    for source, destination in files.items():
        source = ROOT / source
        destination = package / destination
        if source.is_dir():
            shutil.copytree(source, destination, ignore=IGNORE)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)


def apply_edits(profile, package):
    for filename, replacements in profile.get("replace", {}).items():
        path = package / filename
        text = path.read_text(encoding="utf-8")
        for old, new in replacements:
            if old not in text:
                raise ValueError(f"{filename}: update the package rule for {old!r}")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    for filename, addition in profile.get("append", {}).items():
        with (package / filename).open("a", encoding="utf-8") as stream:
            stream.write(addition)


def replace_package(package, destination, stage):
    destination.parent.mkdir(parents=True, exist_ok=True)
    previous = stage / "previous"
    if destination.exists():
        destination.rename(previous)
    try:
        package.rename(destination)
    except OSError:
        if previous.exists():
            previous.rename(destination)
        raise


def main():
    config = read_json(ROOT / "codex/package.json")
    manifest = config["manifest"]
    if isinstance(manifest, str):
        manifest = read_json(ROOT / manifest)
    name = manifest["name"]
    display_name = manifest["extensions"]["com.openai"]["interface"]["displayName"]
    marketplace = config["marketplace"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("codex", "chatgpt"), default="codex")
    parser.add_argument("--output", type=Path, help="generated marketplace or ZIP directory")
    runtime = config.get("python_runtime")
    if runtime:
        parser.add_argument("--bigfix-python", type=Path,
                            help="Python interpreter with bigfix-root-mcp installed")
    args = parser.parse_args()
    output = (args.output or ROOT / "build" / args.profile).resolve()
    output.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix=f".{name}-", dir=output) as directory:
        stage = Path(directory)
        package = stage / name
        profile = config.get(args.profile, {})
        write_json(package / "plugin.json", manifest)
        copy_files(config["files"], package)
        copy_files(profile.get("files", {}), package)
        apply_edits(config, package)
        apply_edits(profile, package)

        if args.profile == "codex":
            if runtime:
                entry = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
                interpreter = args.bigfix_python or ROOT / ".venv" / entry
                if args.bigfix_python and not interpreter.is_file():
                    parser.error(f"Python interpreter does not exist: {interpreter}")
                if interpreter.is_file():
                    (package / runtime).write_text(str(interpreter.absolute()), encoding="utf-8")
            replace_package(package, output / "plugins" / name, stage)
            write_json(output / ".agents/plugins/marketplace.json", {
                "name": marketplace,
                "plugins": [{
                    "name": name,
                    "source": {"source": "local", "path": f"./plugins/{name}"},
                    "interface": {"displayName": display_name},
                }],
            })
            print(output)
        else:
            archive = stage / f"{name}.zip"
            with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
                for path in sorted(package.rglob("*")):
                    if path.is_file():
                        bundle.write(path, path.relative_to(package).as_posix())
            destination = output / archive.name
            archive.replace(destination)
            print(destination)


if __name__ == "__main__":
    main()
