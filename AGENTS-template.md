# AGENTS.md

This template should be included in AGENTS.md of a parent repository, that submodules this skill directory as .agents/skills/bigfix-skill.

## Skills

| Skill | Use it when |
| --- | --- |
| [bigfix-skill](.agents/skills/bigfix-skill/SKILL.md) | The task involves HCL BigFix in any form: Relevance (client or session), ActionScript, Fixlets, Tasks, Analyses, Baselines, `.bes` files, qna / Fixlet Debugger, client settings, the BigFix REST API, or content that runs a scan and reads its results. Read its `SKILL.md` first, then the `reference/` file for the part you are working on, and validate any `.bes` output with `scripts/validate_bes.py` or `scripts/Validate-Bes.ps1` before handing it over. |

## Conventions

- `.bes` files are XML; save them UTF-8 with CRLF line endings (see `workspace.code-workspace`).
- `bigfix-skill` is a git submodule. Change it in its own repository and update the pointer
  here; run `git submodule update --init` after cloning.
- Python tooling uses the repo-local `.venv` (Python 3.14; `pip install lxml` for the validator).
