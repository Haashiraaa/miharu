"""What every check plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from datetime import datetime
from typing import ClassVar

from miharu.plugins import Plugin
from miharu.schemas import Problems, State


class Check(Plugin):
    """Looks at one thing and says what is wrong with it. A new check only has to write `run()`."""

    kind = "check"
    registry: ClassVar = {}

    @abstractmethod
    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        """What is wrong right now: a stable key -> one plain sentence. Empty when all is well.

        `services` are the patterns from miharu.toml. `state` is this check's own dict, saved
        between runs: put only JSON values in it. The sentence is sent to you as it is, so keep
        passwords out of it. If this raises, the alarm says that the check itself is failing."""
