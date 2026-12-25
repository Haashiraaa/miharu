"""Prints messages, for trying miharu out."""

from __future__ import annotations

from miharu.notifiers.base import Notifier


class Console(Notifier):
    name = "console"

    def send(self, subject: str, body: str) -> None:
        print(f"{subject}\n\n{body}", flush=True)
