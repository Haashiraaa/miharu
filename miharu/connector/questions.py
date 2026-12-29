"""What Claude may ask. Every question only reads, and there are no others.

A day that `jobs digest` has saved is read from there. Today, and yesterday until its summary is
made, come from the journal, through the same cleaning.
"""

from __future__ import annotations

import io
import re
import subprocess
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path
from typing import Annotated

from pydantic import Field

from miharu.analysis import LINK, frequent
from miharu.checks.systemd import read_services
from miharu.digest import Day
from miharu.files import load_json
from miharu.lookup import Days
from miharu.schemas import Config, LogLine, ReadLog, SearchLog, Summary
from miharu.sources.base import Source
from miharu.text import Cleaner

READ_S = 20  # seconds for one question
KINDS = 40  # of problem, in one summary

OnDay = Annotated[date, Field(description="YYYY-MM-DD, in UTC. Today is allowed.")]
OfService = Annotated[str, Field(description="A service's name, such as shop-api. Empty: all of them.")]
Clock = Annotated[str, Field(description="HH:MM, in UTC", pattern=r"^\d\d:\d\d$")]


def in_time(lines: Iterator[LogLine]) -> Iterator[LogLine]:
    stop = time.monotonic() + READ_S
    for line in lines:
        if time.monotonic() > stop:
            raise ValueError("there are too many lines: ask for a shorter time with read_log")
        yield line


class Logs(Days):
    """The saved days, and the journal for a day that is not saved yet."""

    def __init__(self, config: Config, root: Path) -> None:
        super().__init__(root)
        self.config = config
        self.cleaner = Cleaner(config.clean, config.alike)
        self.skip = [re.compile(pattern) for pattern in config.digest.skip]

    def is_saved(self, day: date) -> bool:
        """Today never counts as saved: a copy made by hand would stop at that moment."""
        return day < datetime.now(UTC).date() and (self.root / day.isoformat() / "log.txt").is_file()

    def rows(self, day: date, service: str, start: str = "00:00") -> Iterator[str]:
        service = service.removesuffix(".service")
        if self.is_saved(day):
            yield from super().rows(day, service, start)
            return
        for line in self.unsaved(day, start):
            if service and line.service != service:
                continue
            message = self.cleaner.clean(line.message)
            if not any(pattern.search(message) for pattern in self.skip):
                yield f"{line.at:%H:%M:%S} {line.service} {message}"

    def unsaved(self, day: date, start: str = "00:00") -> Iterator[LogLine]:
        now = datetime.now(UTC)
        if day > now.date():
            raise ValueError(f"{day} has not come yet: today is {now.date()} (UTC)")
        at = datetime.combine(day, clock_time.fromisoformat(start), UTC) - timedelta(microseconds=1)
        source = Source.from_choice(self.config.source)
        for line in in_time(iter(source.since(at, now, list(self.config.services)))):
            if line.at.date() > day:
                return
            yield line

    def summary(self, day: date) -> Summary:
        if self.is_saved(day):
            return load_json(self.root / day.isoformat() / "summary.json") or {}
        counted = Day(io.StringIO(), self.config, [])
        counted.written = float("inf")  # type: ignore[assignment]  # only counts, keeps no text
        for line in self.unsaved(day):
            counted.add(line)
        return counted.summary(day)


def problem_rows(summary: Summary) -> list[str]:
    issues = frequent(summary)["issues"]
    rows = [
        f"- {i['level'].lower()} x{i['count']}, {i['first']} to {i['last']}: {kind}"
        for kind, i in list(issues.items())[:KINDS]
    ]
    left_out = len(summary.get("issues", {})) - len(rows)
    return [*rows, *([f"- and {left_out} more kinds"] if left_out > 0 else [])]


class Questions:
    """Each public method is a tool. Its docstring is what Claude is told about it."""

    def __init__(self, config: Config, root: Path) -> None:
        self.config = config
        self.logs = Logs(config, root)

    def services(self) -> str:
        """Which of the app's services run right now, since when, and how often systemd had to
        restart them. Start here when something seems to be down."""
        try:
            units = read_services(list(self.config.services))
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError(f"systemd could not be asked ({type(exc).__name__})") from None
        rows = [
            f"{u['Id']}: {u.get('ActiveState', '?')} ({u.get('SubState', '?')}), "
            f"since {u.get('ActiveEnterTimestamp') or 'never started'}, "
            f"restarts {u.get('NRestarts') or 0}, {u.get('UnitFileState') or 'not installed'}"
            for u in units
        ]
        now = f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
        return "\n".join([f"{self.config.name}, now {now}", *(rows or ["no service matches"])])

    def days(self) -> str:
        """The days that can be read, each with its number of errors and warnings. Use it to see
        when a problem began. Today is never in the list, but can be read too."""
        rows = []
        for folder in sorted(self.logs.root.glob("????-??-??/summary.json"), reverse=True):
            issues = (load_json(folder) or {}).get("issues", {}).values()
            bad = sum(i["count"] for i in issues if i["level"] != "WARNING")
            warnings = sum(i["count"] for i in issues if i["level"] == "WARNING")
            rows.append(f"{folder.parent.name}: errors {bad}, warnings {warnings}")
        return "\n".join([f"today is {datetime.now(UTC):%Y-%m-%d} (UTC)", *(rows or ["no day is saved yet"])])

    def summary(self, day: OnDay) -> str:
        """The kinds of error and warning of one day, how often each came, and between which times
        (UTC). For today it is the day so far. N stands for any number."""
        found = self.logs.summary(day)
        lines = ", ".join(f"{service} {n}" for service, n in found.get("lines", {}).items())
        rows = problem_rows(found) or ["no errors or warnings"]
        return "\n".join([f"{day}, log lines: {lines or 'none'}", *rows])

    def search_log(self, day: OnDay, text: str, service: OfService = "") -> str:
        """Find the lines of one day's log that hold every one of the given words, in any order and
        case. At most 200 lines, the earliest first."""
        return self.logs.search_log(SearchLog(day=day, text=text, service=service))

    def read_log(self, day: OnDay, start: Clock, end: Clock, service: OfService = "") -> str:
        """Read one day's log between two times, both included. Use it to see what happened just
        before a problem. At most 200 lines: ask for a few minutes at a time."""
        return self.logs.read_log(ReadLog(day=day, start=start, end=end, service=service))


def without_links(answer: str) -> str:
    """Someone outside can make an app log a line, and a link in it could be a trap."""
    return LINK.sub("<link>", answer)
