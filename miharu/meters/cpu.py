"""How busy the processors were since the last look."""

from __future__ import annotations

from pathlib import Path

from miharu.meters.base import Meter
from miharu.schemas import Measure, State

STAT = Path("/proc/stat")
IDLE = slice(3, 5)  # idle, and waiting for a disk


class Cpu(Meter):
    name = "cpu"

    def measure(self, state: State) -> list[Measure]:
        # the first 8 only: what comes after is counted in them already
        ticks = [int(n) for n in STAT.read_text(encoding="ascii").split("\n", 1)[0].split()[1:9]]
        now = {"total": sum(ticks), "idle": sum(ticks[IDLE])}
        before = dict(state)
        state.update(now)
        # none on the first look, or when the counters began again with a restart of the server
        if (passed := now["total"] - before.get("total", now["total"])) <= 0:
            return []
        busy = 100 * (1 - (now["idle"] - before["idle"]) / passed)
        return [Measure("CPU", min(100.0, max(0.0, busy)), "%", least=30)]
