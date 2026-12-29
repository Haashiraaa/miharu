"""The logs of everything that is watched, services and containers, as one."""

from __future__ import annotations

import heapq
from collections.abc import Iterator
from datetime import date, datetime

from miharu.schemas import Config, LogLine
from miharu.sources.base import Source
from miharu.sources.docker import Docker


class AllLogs:
    def __init__(self, config: Config) -> None:
        self.parts: list[tuple[Source, list[str]]] = []
        if config.services:
            self.parts.append((Source.from_choice(config.source), list(config.services)))
        if config.containers:
            self.parts.append((Docker(), list(config.containers)))

    def read(self, day: date) -> Iterator[LogLine]:
        return merged([source.read(day, names) for source, names in self.parts])

    def since(self, at: datetime, now: datetime) -> Iterator[LogLine]:
        return merged([source.since(at, now, names) for source, names in self.parts])


def merged(logs: list[Iterator[LogLine]]) -> Iterator[LogLine]:
    return iter(logs[0]) if len(logs) == 1 else heapq.merge(*logs, key=lambda line: line.at)
