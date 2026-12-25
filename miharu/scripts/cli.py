"""The `miharu` command: one short way to run every script.

    miharu                                  # the groups
    miharu setup                            # the scripts in a group, one line each
    miharu setup config                     # run one
    miharu jobs digest --day 2026-12-24     # flags go straight to the script
    miharu jobs digest -h                   # that script's own help

A script is any module in miharu/scripts/<group>/ whose name does not start with "_"; dashes and
underscores in its name are the same thing. Adding a file to a group folder is all it takes to
get a command: nothing here lists them. `python -m miharu.scripts.<group>.<name>` works too.
"""

from __future__ import annotations

import ast
import difflib
import importlib.util
import pkgutil
import runpy
import sys
from pathlib import Path

from miharu.exceptions.errors import MiharuError

SCRIPTS = Path(__file__).resolve().parent
# the order `miharu` lists them in: roughly the order a server meets them
GROUPS = ("setup", "check", "jobs")


def summary(path: Path) -> str:
    """The first paragraph of a file's docstring, on one line, read without importing it."""
    try:
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    except (OSError, SyntaxError):
        return ""
    first = doc.strip().split("\n\n")[0]
    return " ".join(first.split())


def command(name: str) -> str:
    return name.replace("_", "-")


def scripts_in(group: str) -> dict[str, str]:
    """command name -> module, for every script in the group, sorted by name."""
    found = {
        command(m.name): f"miharu.scripts.{group}.{m.name}"
        for m in pkgutil.iter_modules([str(SCRIPTS / group)])
        if not m.name.startswith("_") and not m.ispkg
    }
    return dict(sorted(found.items()))


def module_file(module: str) -> Path:
    spec = importlib.util.find_spec(module)
    assert spec is not None and spec.origin is not None
    return Path(spec.origin)


def list_groups() -> str:
    lines = ["usage: miharu <group> <script> [flags]", ""]
    width = max(len(g) for g in GROUPS)
    for group in GROUPS:
        lines.append(f"  {group:<{width}}  {summary(SCRIPTS / group / '__init__.py')}")
    lines += ["", "miharu <group> lists the scripts in a group."]
    return "\n".join(lines)


def list_scripts(group: str) -> str:
    scripts = scripts_in(group)
    lines = [f"usage: miharu {group} <script> [flags]", ""]
    width = max((len(name) for name in scripts), default=0)
    for name, module in scripts.items():
        lines.append(f"  {name:<{width}}  {summary(module_file(module))}")
    lines += ["", f"miharu {group} <script> -h shows a script's own help."]
    return "\n".join(lines)


def unknown(kind: str, given: str, known: list[str]) -> str:
    close = difflib.get_close_matches(given, known, n=1)
    hint = f" Did you mean {close[0]!r}?" if close else ""
    return f"miharu: no {kind} named {given!r}.{hint} Known: {', '.join(known)}"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help", "help"):
        print(list_groups())
        return 0
    group = args[0]
    if group not in GROUPS:
        print(unknown("group", group, list(GROUPS)), file=sys.stderr)
        return 2
    if len(args) == 1 or args[1] in ("-h", "--help"):
        print(list_scripts(group))
        return 0
    scripts = scripts_in(group)
    name = command(args[1])
    if name not in scripts:
        print(unknown(f"{group} script", name, list(scripts)), file=sys.stderr)
        return 2
    # the script sees its own flags, and argparse names it the way it was typed
    sys.argv = [f"miharu {group} {name}", *args[2:]]
    try:
        runpy.run_module(scripts[name], run_name="__main__")
    except MiharuError as exc:  # a mistake in the settings, say: one sentence, no traceback
        print(f"miharu: {exc}", file=sys.stderr)
        return 1
    except SystemExit as exc:
        code = exc.code
        if code is None or isinstance(code, int):
            return code or 0
        print(code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
