"""What every section plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from datetime import date
from typing import Any, ClassVar

from miharu.plugins import Plugin
from miharu.schemas import LogLine


class Section(Plugin):
    """Adds its own numbers to a day. It sees every line of the day, then gives its data (kept
    in summary.json) and the lines to show. A new section has to write `data()` and `render()`,
    and `see()` when its numbers come from the logs."""

    kind = "section"
    registry: ClassVar = {}

    def see(self, line: LogLine) -> None:  # noqa: B027
        """One line of the day, already cleaned."""

    @abstractmethod
    def data(self, day: date) -> Any:  # noqa: ANN401
        """What to save for the day, as JSON values: its text is cleaned like a log line. Called
        once, after every line was seen."""

    @abstractmethod
    def render(self, today: Any, before: list[Any]) -> list[str]:  # noqa: ANN401
        """The lines to show. `before` is the data of the days still kept, the day before first,
        None where nothing was saved."""
