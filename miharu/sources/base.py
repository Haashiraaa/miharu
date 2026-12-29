"""What every source plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import ClassVar

from miharu.plugins import Plugin
from miharu.schemas import LogLine


class Source(Plugin):
    """Reads logs. A new source only has to write `read()`."""

    kind = "source"
    registry: ClassVar = {}

    @abstractmethod
    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        """That day's lines (UTC), oldest first, for services matching the patterns.
        Raises SourceError when they cannot be read."""

    def since(self, at: datetime, now: datetime, services: list[str]) -> Iterator[LogLine]:
        """The lines after `at`, oldest first. Asked every minute, so a source that can start in
        the middle of a day should do that; this reads the whole day and skips."""
        day = at.date()
        while day <= now.date():
            yield from (line for line in self.read(day, services) if line.at > at)
            day += timedelta(days=1)
