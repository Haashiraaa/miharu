"""The systemd journal, through `journalctl`."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

from miharu.exceptions.errors import SourceError
from miharu.schemas import LogLine
from miharu.sources.base import Source

OWN = "miharu-"  # its own runs are not news


def parse_entry(raw: str) -> LogLine | None:
    """One line of `journalctl -o json`. None for what is not a service's log line."""
    try:
        entry = json.loads(raw)
        message = entry["MESSAGE"]
        at = datetime.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1_000_000, UTC)
    except (ValueError, KeyError, TypeError):
        return None
    if isinstance(message, list):  # journalctl gives bytes when a line is not plain text
        message = bytes(message).decode("utf-8", errors="replace")
    # systemd's own lines about a service name it in UNIT
    unit = str(entry.get("UNIT") or entry.get("_SYSTEMD_UNIT") or "").removesuffix(".service")
    if not isinstance(message, str) or not unit or unit.startswith(OWN):
        return None
    return LogLine(at, unit, message)


def command(day: date, services: list[str]) -> list[str]:
    cmd = ["journalctl", "-o", "json", "--no-pager", "--quiet"]
    cmd += [f"--unit={service}" for service in services]
    until = day + timedelta(days=1)
    return [*cmd, "--since", f"{day} 00:00:00 UTC", "--until", f"{until} 00:00:00 UTC"]


class Journald(Source):
    """Needs to run as root or in the systemd-journal group."""

    name = "journald"

    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        try:
            proc = subprocess.Popen(
                command(day, services), stdout=subprocess.PIPE, text=True, errors="replace"
            )
        except OSError as exc:
            raise SourceError(f"journalctl could not be started: {exc.strerror}") from exc
        with proc:
            assert proc.stdout is not None
            for raw in proc.stdout:
                if (line := parse_entry(raw)) is not None:
                    yield line
        if proc.returncode:
            raise SourceError(f"journalctl failed (exit code {proc.returncode})")
