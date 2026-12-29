"""Any day's log, today's too: a day that `jobs digest` has saved is read from there. Today, and
yesterday until its summary is made, come from the journal, through the same cleaning."""

from __future__ import annotations

import io
import re
import subprocess
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path

from miharu import containers
from miharu.analysis import frequent
from miharu.checks.systemd import read_services
from miharu.digest import Day
from miharu.exceptions.errors import SourceError
from miharu.files import load_json
from miharu.lookup import Days
from miharu.schemas import Config, LogLine, Summary
from miharu.sources.all import AllLogs
from miharu.text import Cleaner

READ_S = 20  # seconds for one look
KINDS = 40  # of problem, in one summary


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
        for line in in_time(AllLogs(self.config).since(at, now)):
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


def summary_text(day: date, summary: Summary) -> str:
    lines = ", ".join(f"{service} {n}" for service, n in summary.get("lines", {}).items())
    return "\n".join([f"{day}, log lines: {lines or 'none'}", *(problem_rows(summary) or ["no errors or warnings"])])


def containers_rows(config: Config) -> list[str]:
    try:
        found = containers.matching(config.containers)
    except SourceError as exc:
        return [str(exc)]
    return [
        f"{c.name}: {c.status}, since {c.since}, restarts {c.restarts}, image {c.image}{', unhealthy' if c.unhealthy else ''}"
        for c in found
    ]


def services_text(config: Config) -> str:
    """Which services and containers run right now, since when, and how often systemd restarted them."""
    try:
        units = read_services(list(config.services)) if config.services else []
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"systemd could not be asked ({type(exc).__name__})") from None
    rows = [
        f"{u['Id']}: {u.get('ActiveState', '?')} ({u.get('SubState', '?')}), "
        f"since {u.get('ActiveEnterTimestamp') or 'never started'}, "
        f"restarts {u.get('NRestarts') or 0}, {u.get('UnitFileState') or 'not installed'}"
        for u in units
    ]
    if config.containers:
        rows += containers_rows(config)
    now = f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
    return "\n".join([f"{config.name}, now {now}", *(rows or ["nothing matches"])])
