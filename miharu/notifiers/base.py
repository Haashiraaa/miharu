"""What every notifier plug-in looks like."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

from miharu.plugins import Plugin


class Notifier(Plugin):
    """Delivers messages somewhere. A new channel only has to write `send()`."""

    kind = "notifier"
    registry: ClassVar = {}

    @abstractmethod
    def send(self, subject: str, body: str) -> None:
        """Deliver one plain-text message, with a time limit. Raises when it did not arrive:
        SendFailed with a sentence that is safe to print, or any other error."""
