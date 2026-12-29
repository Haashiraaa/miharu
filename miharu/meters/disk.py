"""How full each disk is."""

from __future__ import annotations

import os
from pathlib import Path

from miharu.meters.base import Meter
from miharu.schemas import Measure, State

MOUNTS = Path("/proc/self/mounts")


def places(mounts: str) -> list[str]:
    """Where each real disk that can be written to is mounted, once per disk."""
    found: dict[str, str] = {}
    for line in mounts.splitlines():
        device, place, _kind, options = line.split(" ")[:4]
        if device.startswith("/dev/") and not device.startswith("/dev/loop") and "rw" in options.split(","):
            found.setdefault(device, place.replace("\\040", " "))
    return list(found.values())


def percent_used(place: str) -> float | None:
    """As `df` counts it: what is kept for root is not free."""
    disk = os.statvfs(place)
    used = disk.f_blocks - disk.f_bfree
    total = used + disk.f_bavail
    return 100 * used / total if total else None


class Disk(Meter):
    name = "disk"

    def measure(self, state: State) -> list[Measure]:
        measures = []
        for place in places(MOUNTS.read_text(encoding="utf-8")):
            try:
                used = percent_used(place)
            except OSError:  # not for this user to see, or just taken out
                continue
            if used is not None:
                measures.append(Measure(f"Disk {place}", used, "%", least=8, almost=90, fills=True))
        return measures
