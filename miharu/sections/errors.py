"""Errors your app saved with haashi's JsonlErrorLogger, counted by kind and with a traceback of
each: far more to go on than the one line that reaches the journal."""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime
from itertools import islice
from pathlib import Path
from typing import Any

from haashi.utility import JsonlErrorLogger

from miharu.schemas import ErrorsSettings
from miharu.sections.base import Section

BACKUPS = 20  # rotated files looked at, if there are that many
KINDS = 30  # kept for a day, the most frequent first
SHOWN = 5
TRACEBACK = 20  # lines, from the end: where it was raised


def entries(path: Path, day: date) -> Iterator[dict[str, Any]]:
    """The day's entries (UTC) in one error log, its rotated files included, oldest first."""
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"there is no error log at {path}")
    for entry in JsonlErrorLogger(backups=BACKUPS).view_error_entries(path, limit=None):
        if isinstance(entry, dict) and (at := when(entry)) and at.date() == day:
            yield {**entry, "at": f"{at:%H:%M}"}


def when(entry: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(entry.get("timestamp"))).astimezone(UTC)
    except ValueError:
        return None


def kind(entry: dict[str, Any]) -> str:
    where = re.sub(r"\d+", "N", str(entry.get("context") or "unspecified"))
    return f"{entry.get('type', 'Error')} in {where}"[:200]


class Errors(Section):
    name = "errors"
    settings_model = ErrorsSettings
    settings: ErrorsSettings

    def data(self, day: date) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for path in self.settings.files:
            for entry in entries(path, day):
                known = found.setdefault(kind(entry), {"count": 0, "first": entry["at"]})
                known["count"] += 1
                known["last"] = entry["at"]
                known["message"] = str(entry.get("message", ""))[:500]
                known["traceback"] = str(entry.get("traceback", "")).splitlines()[-TRACEBACK:]
        ranked = sorted(found.items(), key=lambda item: -item[1]["count"])
        return dict(islice(ranked, KINDS))

    def render(self, today: dict[str, dict[str, Any]], before: list[Any]) -> list[str]:
        def total(data: dict[str, dict[str, Any]]) -> int:
            return sum(e["count"] for e in data.values())

        past = f" (the day before {total(before[0])})" if before and before[0] is not None else ""
        lines = [f"Errors saved with a traceback: {total(today)}{past}"]
        return lines + [f"- x{e['count']} {name}" for name, e in islice(today.items(), SHOWN)]
