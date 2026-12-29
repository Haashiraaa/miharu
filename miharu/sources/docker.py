"""The logs of Docker containers, through `docker logs`.

Docker throws a container's log away with the container, and a deploy makes a new one. Only with
Docker's journald log driver do the lines outlive it: then they are read from the journal, by name.
"""

from __future__ import annotations

import heapq
import json
import re
import subprocess
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

from miharu.containers import matching
from miharu.exceptions.errors import SourceError
from miharu.schemas import LogLine
from miharu.sources.base import Source

COLOUR = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def output(cmd: list[str], what: str) -> Iterator[str]:
    """The program's lines as they come. What it says on both its channels is log."""
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    except OSError as exc:
        raise SourceError(f"{cmd[0]} could not be started: {exc.strerror}") from exc
    with proc:
        assert proc.stdout is not None
        yield from proc.stdout
    if proc.returncode:
        raise SourceError(f"{what} could not be read (exit code {proc.returncode})")


def parse_row(raw: str, name: str) -> LogLine | None:
    """A line of `docker logs --timestamps`: the time, a space, and what was printed."""
    stamp, _, message = raw.rstrip("\r\n").partition(" ")
    try:
        at = datetime.fromisoformat(stamp).astimezone(UTC)
    except ValueError:
        return None
    return LogLine(at, name, COLOUR.sub("", message))


def parse_entry(raw: str) -> LogLine | None:
    """A line of `journalctl -o json` that Docker wrote."""
    try:
        entry = json.loads(raw)
        message = entry["MESSAGE"]
        at = datetime.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1_000_000, UTC)
        name = entry["CONTAINER_NAME"]
    except (ValueError, KeyError, TypeError):
        return None
    if isinstance(message, list):  # journalctl gives bytes when a line is not plain text
        message = bytes(message).decode("utf-8", errors="replace")
    return LogLine(at, name, COLOUR.sub("", message)) if isinstance(message, str) else None


def from_docker(name: str, start: datetime, end: datetime) -> Iterator[LogLine]:
    when = ["--since", start.isoformat(), "--until", end.isoformat()]
    rows = output(["docker", "logs", "--timestamps", *when, name], f"the log of {name}")
    yield from (line for raw in rows if (line := parse_row(raw, name)))


def from_journal(names: list[str], start: datetime, end: datetime) -> Iterator[LogLine]:
    when = ["--since", f"@{int(start.timestamp())}", "--until", f"@{int(end.timestamp()) + 1}"]
    cmd = ["journalctl", "-o", "json", "--no-pager", "--quiet", *when, *(f"CONTAINER_NAME={n}" for n in names)]
    yield from (line for raw in output(cmd, "the journal") if (line := parse_entry(raw)))


class Docker(Source):
    """Needs to run as root or in the docker group."""

    name = "docker"

    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        end = start + timedelta(days=1)
        yield from (line for line in self.between(start, end, services) if start <= line.at < end)

    def since(self, at: datetime, now: datetime, services: list[str]) -> Iterator[LogLine]:
        yield from (line for line in self.between(at, now, services) if line.at > at)

    def between(self, start: datetime, end: datetime, names: list[str]) -> Iterator[LogLine]:
        found = matching(names)
        kept = [c.name for c in found if c.log_driver == "journald"]
        logs = [from_docker(c.name, start, end) for c in found if c.log_driver not in ("journald", "none")]
        if kept:
            logs.append(from_journal(kept, start, end))
        yield from heapq.merge(*logs, key=lambda line: line.at)
