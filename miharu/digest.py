"""Reads one day of logs, saves a cleaned copy and a summary, and writes the message.

Each day gets a folder <data>/digest/<day>/ with log.txt (private data removed), summary.json and
summary.txt, so that days can be compared. Days are UTC.
"""

from __future__ import annotations

import re
import shutil
from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Any, TextIO

from haashi.utility import FileHandler

from miharu.files import load_json, save_json
from miharu.logger import report_error
from miharu.releases import ReleasesOfDay
from miharu.report import render
from miharu.schemas import Config, LogLine, Message, Summary
from miharu.sections import Counts, Errors, Requests  # noqa: F401  (importing registers them)
from miharu.sections.base import Section
from miharu.sources import Journald  # noqa: F401
from miharu.sources.base import Source
from miharu.text import Cleaner

MAX_LOG_CHARS = 50_000_000  # one day's cleaned log; past it only the counting goes on
MAX_KINDS = 1000  # different warnings and errors kept apart per day
STARTED = re.compile(r"^Started \S+\.service\b")
CRASHED = re.compile(r"^\S+\.service: (?:Main process exited|Failed with result)")


# ---------- counting ----------


class Day:
    """Counts one day's lines, and writes the cleaned ones to `out` on the way."""

    def __init__(self, out: TextIO, config: Config, sections: list[Section]) -> None:
        self.out = out
        self.cleaner = Cleaner(config.clean, config.alike)
        self.skip = [re.compile(pattern) for pattern in config.digest.skip]
        self.sections = sections
        self.written = 0
        self.lines: Counter[str] = Counter()
        self.starts: Counter[str] = Counter()
        self.crashes: Counter[str] = Counter()
        self.issues: dict[str, dict[str, Any]] = {}

    def add(self, line: LogLine) -> None:
        cleaned = LogLine(line.at, line.service, self.cleaner.clean(line.message))
        self.lines[line.service] += 1
        for section in self.sections:
            section.see(cleaned)
        if any(pattern.search(cleaned.message) for pattern in self.skip):
            return
        if STARTED.match(cleaned.message):
            self.starts[line.service] += 1
        elif CRASHED.match(cleaned.message):
            self.crashes[line.service] += 1
        self.write(f"{line.at:%H:%M:%S} {line.service} {cleaned.message}\n")
        self.note_issue(cleaned)

    def write(self, row: str) -> None:
        if self.written > MAX_LOG_CHARS:
            return
        self.written += len(row)
        self.out.write(row if self.written <= MAX_LOG_CHARS else "(cut: too long)\n")

    def note_issue(self, line: LogLine) -> None:
        if (found := self.cleaner.issue(line)) is None:
            return
        name, key = found
        if key not in self.issues and len(self.issues) >= MAX_KINDS:
            key = f"{line.service}: (other)"
        at = f"{line.at:%H:%M}"
        new = {"level": name, "count": 0, "first": at, "example": line.message[:300]}
        issue = self.issues.setdefault(key, new)
        issue["count"] += 1
        issue["last"] = at

    def clean(self, value: Any) -> Any:  # noqa: ANN401
        """A section's data can hold private text that never was a log line."""
        if isinstance(value, dict):
            return {self.cleaner.clean(str(k)): self.clean(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.clean(v) for v in value]
        return self.cleaner.clean(value) if isinstance(value, str) else value

    def summary(self, day: date) -> Summary:
        return {
            "day": day.isoformat(),
            "lines": dict(self.lines),
            "starts": dict(self.starts),
            "crashes": dict(self.crashes),
            "issues": self.issues,
            "sections": {s.name: self.clean(section_data(s, day)) for s in self.sections},
        }


def section_data(section: Section, day: date) -> Any:  # noqa: ANN401
    """None when it fails: the logs are the more important half, so the day still gets saved."""
    try:
        return section.data(day)
    except Exception as exc:
        report_error(f"section {section.name} failed", exc, context=f"digest: {section.name}")
        return None


# ---------- the folders ----------


def prune(root: Path, today: date, keep_days: int) -> None:
    """Remove day folders older than keep_days. Anything not named like a day is left alone."""
    for folder in root.iterdir():
        try:
            day = date.fromisoformat(folder.name)
        except ValueError:
            continue
        if folder.is_dir() and not folder.is_symlink() and day < today - timedelta(days=keep_days):
            shutil.rmtree(folder)


def saved_days(root: Path, before: date, keep_days: int) -> list[Summary | None]:
    """The summaries still kept, the day before `before` first. None where nothing was saved."""
    days = (before - timedelta(days=n) for n in range(1, keep_days + 1))
    return [load_json(root / day.isoformat() / "summary.json") for day in days]


def write_day(config: Config, root: Path, day: date, lines: Iterable[LogLine]) -> Message:
    """Write the day's folder and return the message."""
    folder = root / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    sections = [Section.from_choice(choice) for choice in config.sections]
    if config.releases:
        sections.insert(0, ReleasesOfDay())
    part = folder / "log.part"  # takes its place at the end: a failed read keeps the old log
    with part.open("w", encoding="utf-8") as out:
        counted = Day(out, config, sections)
        for line in lines:
            counted.add(line)
    part.replace(folder / "log.txt")
    today = counted.summary(day)
    message = render(today, saved_days(root, day, config.digest.keep_days), sections, config.digest.shown)
    save_json(folder / "summary.json", today)
    FileHandler().save_txt(message.body + "\n", folder / "summary.txt")
    return message


def run(config: Config, root: Path, day: date) -> Message:
    source = Source.from_choice(config.source)
    return write_day(config, root, day, source.read(day, list(config.services)))
