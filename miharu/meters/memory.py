"""How much of the memory is in use, without what Linux only borrows to be faster."""

from __future__ import annotations

from pathlib import Path

from miharu.meters.base import Meter
from miharu.schemas import Measure, State

MEMINFO = Path("/proc/meminfo")


class Memory(Meter):
    name = "memory"

    def measure(self, state: State) -> list[Measure]:
        rows = (line.split(":", 1) for line in MEMINFO.read_text(encoding="ascii").splitlines())
        kb = {name: int(rest.split()[0]) for name, rest in rows}
        used = 100 * (1 - kb["MemAvailable"] / kb["MemTotal"])
        return [Measure("Memory", used, "%", least=15, almost=95)]
