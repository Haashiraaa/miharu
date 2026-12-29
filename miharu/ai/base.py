"""What every AI plug-in looks like."""

from __future__ import annotations

import subprocess
from abc import abstractmethod
from typing import ClassVar

from miharu.exceptions.errors import ConfigError, SourceError
from miharu.plugins import Plugin
from miharu.schemas import Answer, Tool


class AI(Plugin):
    """Lets one model look things up and write an answer. A new provider only has to write
    `write()`, and must keep to its own spending limit."""

    kind = "ai"
    registry: ClassVar = {}

    def spend_at_most(self, usd: float) -> None:
        """For a small job: a lower limit than the one in the settings."""
        if "max_usd" not in type(self.settings).model_fields:
            raise ConfigError(f"[explain] needs an AI with a max_usd setting, and {self.name!r} has none")
        self.settings = self.settings.model_copy(update={"max_usd": usd})

    @abstractmethod
    def write(self, instructions: str, question: str, tools: list[Tool]) -> Answer:
        """The model's answer after as many look-ups as it needs and may have.
        Raises AIFailed, with a sentence that is safe to print."""


def use(tools: list[Tool], name: str, given: object) -> tuple[str, bool]:
    """Run one look-up the model asked for: (what it found, whether it worked). The model gets
    a mistake back as text, so that it can try again."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None or not isinstance(given, dict):
        return f"there is no tool {name!r} that takes this", False
    try:
        return tool.run(given), True
    except (ValueError, OSError, SourceError, subprocess.SubprocessError) as exc:  # a ValidationError is a ValueError
        return f"that did not work: {type(exc).__name__}: {str(exc)[:500]}", False
