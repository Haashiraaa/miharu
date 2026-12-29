"""What the AI may look at. Every look-up only reads, and there are no others.

It can read the cleaned logs and summaries, run the commands named in miharu.toml (exactly as
written there: it picks one by name and can't add to it) and, when `code_dir` is set, read files
that git tracks in that folder. It can't write, open a shell or reach the network. Command output
and code go through the same cleaning as the logs.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from datetime import date
from itertools import islice
from pathlib import Path, PurePath
from typing import Any, TypeVar

from pydantic import BaseModel

from miharu.schemas import ReadCode, ReadLog, ReportConfig, RunCommand, SearchCode, SearchLog, Tool
from miharu.text import Cleaner

MAX_CHARS = 16_000  # of one look-up's answer
MAX_ROWS = 200
MAX_FILE = 1_000_000  # bytes; a bigger file is data, not code
COMMAND_S = 20
S = TypeVar("S", bound=BaseModel)
SECRET_FILES = (".env*", "*.env", "*.pem", "*.key", "id_*", "*secret*", "*credential*")


def make(name: str, model: type[S], run: Callable[[S], str]) -> Tool:
    """A look-up whose input is checked first. Its docstring is what the AI is told about it."""

    def checked(given: dict[str, Any]) -> str:
        return run(model.model_validate(given))

    return Tool(name, " ".join((run.__doc__ or "").split()), model, checked)


def shorten(rows: Iterator[str], nothing: str) -> str:
    found = list(islice(rows, MAX_ROWS + 1))
    text = "\n".join(found[:MAX_ROWS])
    if len(found) > MAX_ROWS or len(text) > MAX_CHARS:
        return text[:MAX_CHARS] + "\n(there is more: ask for less at a time)"
    return text or nothing


def matches(row: str, text: str) -> bool:
    return all(word in row.lower() for word in text.lower().split())


# ---------- the saved days ----------


class Days:
    def __init__(self, root: Path) -> None:
        self.root = root

    def rows(self, day: date, service: str, start: str = "00:00") -> Iterator[str]:
        """Rows look like "09:14:33 shop-api [ERROR] ...". What is before `start` may be left out."""
        path = self.root / day.isoformat() / "log.txt"
        if not path.is_file():
            raise ValueError(f"no log is saved for {day}")
        with path.open(encoding="utf-8") as log:
            for row in log:
                if not service or row.split(" ", 2)[1:2] == [service]:
                    yield row.rstrip("\n")

    def search_log(self, given: SearchLog) -> str:
        """Find the lines of one day's log that hold every one of the given words, in any order
        and case. Use it to see whether a problem was there on another day. Leave service empty
        for all services."""
        rows = (r for r in self.rows(given.day, given.service) if matches(r, given.text))
        return shorten(rows, "no line has all of these words")

    def read_log(self, given: ReadLog) -> str:
        """Read one day's log between two times (HH:MM, UTC, both included). Use it to see what
        happened just before a problem. Leave service empty for all services."""
        rows = (r for r in self.rows(given.day, given.service, given.start) if given.start <= r[:5] <= given.end)
        return shorten(rows, "nothing was logged then")


# ---------- the commands ----------


class Commands:
    def __init__(self, commands: dict[str, list[str]], cleaner: Cleaner) -> None:
        self.commands = commands
        self.cleaner = cleaner

    def run_command(self, given: RunCommand) -> str:
        """Run one of the owner's read-only commands and see its output as of now, not as of the
        day of the report. The names are listed in the task."""
        if given.name not in self.commands:
            raise ValueError(f"the commands are: {', '.join(self.commands)}")
        done = subprocess.run(
            self.commands[given.name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=COMMAND_S,
        )
        rows = (self.cleaner.clean(row) for row in done.stdout.splitlines())
        return f"exit code {done.returncode}\n{shorten(rows, 'no output')}"


# ---------- the code ----------


class Code:
    def __init__(self, folder: Path, cleaner: Cleaner) -> None:
        self.folder = folder.expanduser().resolve()
        self.cleaner = cleaner

    def files(self) -> list[str]:
        """What git tracks, so an ignored .env is never among them, less anything that sounds
        like a secret all the same."""
        out = subprocess.run(
            ["git", "-C", str(self.folder), "ls-files", "-z"],
            capture_output=True,
            text=True,
            timeout=COMMAND_S,
        )
        if out.returncode:
            raise ValueError("git could not list the files of code_dir")
        return [name for name in out.stdout.split("\0") if name and self.allowed(name)]

    def allowed(self, name: str) -> bool:
        path = self.folder / name
        if any(PurePath(part.lower()).match(p) for part in PurePath(name).parts for p in SECRET_FILES):
            return False
        # a link could lead out of the folder
        inside = path.resolve() == path
        return inside and path.is_file() and path.stat().st_size <= MAX_FILE

    def rows(self, name: str) -> Iterator[str]:
        text = (self.folder / name).read_text(encoding="utf-8", errors="replace")
        for number, row in enumerate(text.splitlines(), 1):
            yield f"{name}:{number}: {self.cleaner.clean(row)}"

    def search_code(self, given: SearchCode) -> str:
        """Find the lines of the app's code that hold every one of the given words, in any case.
        Use it to find where a log message is written."""
        rows = (r for name in self.files() for r in self.rows(name) if matches(r, given.text))
        return shorten(rows, "no line has all of these words")

    def read_code(self, given: ReadCode) -> str:
        """Read a file of the app's code from a line number on, by the name search_code gives."""
        if given.file not in self.files():
            raise ValueError("no such file: use a name that search_code gave")
        return shorten(islice(self.rows(given.file), given.line - 1, None), "the file ends before that")


def tools(root: Path, config: ReportConfig, cleaner: Cleaner) -> list[Tool]:
    days = Days(root)
    found = [make("search_log", SearchLog, days.search_log), make("read_log", ReadLog, days.read_log)]
    if config.commands:
        found.append(make("run_command", RunCommand, Commands(config.commands, cleaner).run_command))
    if config.code_dir:
        code = Code(config.code_dir, cleaner)
        found.append(make("search_code", SearchCode, code.search_code))
        found.append(make("read_code", ReadCode, code.read_code))
    return found
