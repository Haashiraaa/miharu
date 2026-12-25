"""What every source plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterator
from datetime import date
from typing import ClassVar

from miharu.plugins import Plugin
from miharu.schemas import LogLine


class Source(Plugin):
    """Reads one day of logs. A new source only has to write `read()`."""

    kind = "source"
    registry: ClassVar = {}

    @abstractmethod
    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        """That day's lines (UTC), oldest first, for services matching the patterns.
        Raises SourceError when they cannot be read."""
