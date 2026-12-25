"""Web requests by kind of answer, read from access log lines."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date
from typing import Any

from miharu.schemas import LogLine, RequestsSettings
from miharu.sections.base import Section


class Requests(Section):
    """Shows how many requests came in, and how many of them the server failed (5xx)."""

    name = "requests"
    settings_model = RequestsSettings
    settings: RequestsSettings

    def __init__(self, settings: Any = None) -> None:  # noqa: ANN401
        super().__init__(settings)
        self.pattern = re.compile(self.settings.pattern)
        self.kinds: Counter[str] = Counter()

    def see(self, line: LogLine) -> None:
        if found := self.pattern.search(line.message):
            self.kinds[f"{found.group(1)[0]}xx"] += 1

    def data(self, day: date) -> dict[str, int]:
        return dict(self.kinds)

    def render(self, today: dict[str, int], before: list[Any]) -> list[str]:
        if not today:
            return []
        return [f"Web requests: {sum(today.values())}, failed (5xx): {today.get('5xx', 0)}"]
