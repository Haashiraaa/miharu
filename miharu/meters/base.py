"""What every meter plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

from miharu.plugins import Plugin
from miharu.schemas import Measure, State


class Meter(Plugin):
    """Reads one or more numbers, every minute. A new meter only has to write `measure()`; learning
    what is usual, and telling, is done for it."""

    kind = "meter"
    registry: ClassVar = {}

    @abstractmethod
    def measure(self, state: State) -> list[Measure]:
        """The numbers right now. Empty when there is nothing to measure at the moment. `state` is
        this meter's own dict, saved between runs. If this raises, the alarm says so."""
