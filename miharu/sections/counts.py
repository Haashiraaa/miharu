"""Counts the log lines you name, and points out a day with far more of them than usual.

For what is no error on its own but is one when it piles up: skipped orders, refused logins.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date
from typing import Any

from miharu.schemas import CountsSettings, LogLine
from miharu.sections.base import Section

KINDS = 50  # kept apart for a day
MIN_DAYS = 3  # saved days before anything can be called unusual


class Counts(Section):
    """A pattern with a group is counted apart for each text the group finds."""

    name = "counts"
    title = "Counted"
    settings_model = CountsSettings
    settings: CountsSettings

    def __init__(self, settings: Any = None) -> None:  # noqa: ANN401
        super().__init__(settings)
        self.patterns = {name: re.compile(p) for name, p in self.settings.lines.items()}
        self.found: Counter[str] = Counter()

    def see(self, line: LogLine) -> None:
        for name, pattern in self.patterns.items():
            if hit := pattern.search(line.message):
                part = hit.group(1) if pattern.groups else None
                self.found[f"{name}: {part[:80]}" if part else name] += 1

    def data(self, day: date) -> dict[str, int]:
        return dict(self.found.most_common(KINDS))

    def render(self, today: dict[str, int], before: list[Any]) -> list[str]:
        if not today:
            return [f"{self.title}: none"]
        ranked = sorted(today.items(), key=lambda item: -item[1])
        return [f"{self.title}: " + ", ".join(f"{name} {n}" for name, n in ranked), *self.jumps(ranked, before)]

    def jumps(self, ranked: list[tuple[str, int]], before: list[Any]) -> list[str]:
        days = [day for day in before if day is not None]
        if len(days) < MIN_DAYS:
            return []
        lines = []
        for name, n in ranked:
            usual = sum(day.get(name, 0) for day in days) / len(days)
            if n >= self.settings.at_least and n >= usual * self.settings.jump:
                lines.append(f"- JUMP {name}: {n}, usually about {usual:.1f} a day")
        return lines
