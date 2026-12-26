"""Runs your own commands once a day, and lets the alarm speak when one fails.

This finds what a running service and a clean log can't show: the app does its work, but wrongly.
`miharu jobs tests` runs the commands and saves how they went in <data>/tests/. The alarm reads
that every minute, so a failed test is told, repeated and called over like any other problem, and
so is a test that has stopped running.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from haashi.utility import FileHandler

from miharu.checks.base import Check
from miharu.files import data_dir, load_json, save_json
from miharu.schemas import DailyTestsConfig, Problems, State
from miharu.text import JOIN, Cleaner

LATE = timedelta(hours=26)  # daily, and time for a slow run
TELLING = re.compile(r"\b(?:FAIL(?:ED|URE)?|ERROR)\b")
TOLD_LINES = 5
TOLD_CHARS = 600


def folder() -> Path:
    return data_dir() / "tests"


# ---------- running them ----------


def attempt(command: list[str], minutes: int) -> tuple[str | None, str]:
    """(what went wrong or None, everything it printed)."""
    try:
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=minutes * 60,
        )
    except subprocess.TimeoutExpired as exc:
        return f"took longer than {minutes} minutes", (exc.stdout or b"").decode(errors="replace")
    except OSError as exc:
        return f"could not be started ({exc.strerror})", ""
    wrong = f"failed (exit code {done.returncode})" if done.returncode else None
    return wrong, done.stdout.decode(errors="replace")


def telling(rows: list[str]) -> str:
    """The lines worth reading on a phone: those that say FAIL or ERROR, or else the last few."""
    rows = list(dict.fromkeys(row.strip() for row in rows if row.strip()))  # each one once
    marked = [row for row in rows if TELLING.search(row)][:TOLD_LINES]
    return JOIN.join(marked or rows[-3:])[:TOLD_CHARS]


def run(tests: DailyTestsConfig, cleaner: Cleaner, clock: Callable[[], datetime]) -> dict[str, str | None]:
    """Run every test and save how it went. Returns what went wrong with each, None for nothing."""
    path = folder() / "results.json"
    saved = load_json(path) or {}
    results = {name: saved[name] for name in tests.commands if name in saved}
    for name, command in tests.commands.items():
        wrong, output = attempt(command, tests.minutes)
        rows = [cleaner.clean(row) for row in output.splitlines()]
        FileHandler().save_txt("\n".join(rows) + "\n", folder() / f"{name}.txt")
        results[name] = {"at": clock().isoformat(), "wrong": wrong, "says": telling(rows)}
        save_json(path, results)  # after each, so that a run cut short keeps what it found
    return {name: results[name]["wrong"] for name in tests.commands}


# ---------- telling about them ----------


class DailyTests(Check):
    """Added to the alarm by itself when [tests] is filled in."""

    name = "daily-tests"
    settings_model = DailyTestsConfig
    settings: DailyTestsConfig

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        saved = load_json(folder() / "results.json") or {}
        first_look: dict[str, str] = state.setdefault("first_look", {})
        problems: Problems = {}
        for name in self.settings.commands:
            result = saved.get(name)
            last = result["at"] if result else first_look.setdefault(name, now.isoformat())
            if result and result["wrong"]:
                says = f" It says: {result['says']}" if result["says"] else ""
                problems[name] = f"The daily test {name!r} {result['wrong']}.{says}"
            if now - datetime.fromisoformat(last) > LATE:
                since = f"since {last[:16].replace('T', ' ')} UTC" if result else "yet"
                problems[f"late:{name}"] = (
                    f"The daily test {name!r} has not run {since}. Its timer comes from: miharu setup timers"
                )
        return problems
