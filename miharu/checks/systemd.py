"""Every enabled service is running, and none keeps crashing and being restarted."""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta
from typing import Any

from miharu.checks.base import Check
from miharu.schemas import Problems, State, SystemdSettings

PROPERTIES = "Id,ActiveState,SubState,UnitFileState,Type,NRestarts,ActiveEnterTimestamp"
Unit = dict[str, str]


def read_services(services: list[str]) -> list[Unit]:
    """What systemd says about each matching service it knows: one dict of properties each."""
    out = subprocess.run(
        ["systemctl", "show", *services, "--all", "--no-pager", "-p", PROPERTIES],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    ).stdout
    blocks = [b for b in out.strip().split("\n\n") if b.strip()]
    return [dict(line.split("=", 1) for line in b.splitlines() if "=" in line) for b in blocks]


def watched(units: list[Unit]) -> list[Unit]:
    """The services meant to be up all the time: enabled ones, not the timers' one-off jobs."""
    return [u for u in units if u.get("UnitFileState") == "enabled" and u.get("Type") != "oneshot"]


def stopped(units: list[Unit]) -> Problems:
    return {
        f"down:{u['Id']}": f"{u['Id']} is not running (systemd says {u.get('ActiveState', '?')}, "
        f"{u.get('SubState', '?')})."
        for u in units
        if u.get("ActiveState") not in ("active", "reloading")
    }


def rises(history: list[list[Any]]) -> int:
    """Restarts over the history. systemd's counter goes back to 0 on a manual start, so only
    its rises are added up."""
    return sum(max(0, b[1] - a[1]) for a, b in zip(history, history[1:], strict=False))


class Systemd(Check):
    """A crash loop can look "active" at every look, so the restart counter is remembered."""

    name = "systemd"
    settings_model = SystemdSettings
    settings: SystemdSettings

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        units = watched(read_services(services))
        if not units:
            return {"none": f"No enabled service matches {', '.join(services)}."}
        return {**stopped(units), **self.loops(units, state, now)}

    def loops(self, units: list[Unit], state: State, now: datetime) -> Problems:
        minutes = self.settings.loop_minutes
        known: dict[str, list[list[Any]]] = state.get("restarts", {})
        fresh: dict[str, list[list[Any]]] = {}
        problems: Problems = {}
        for unit in units:
            name = unit["Id"]
            kept = [r for r in known.get(name, []) if self.recent(r[0], now)]
            fresh[name] = [*kept, [now.isoformat(), int(unit.get("NRestarts") or 0)]]
            if (count := rises(fresh[name])) >= self.settings.loop_restarts:
                problems[f"loop:{name}"] = (
                    f"{name} keeps crashing: {count} restarts in the last {minutes} minutes."
                )
        state["restarts"] = fresh
        return problems

    def recent(self, at: str, now: datetime) -> bool:
        return now - datetime.fromisoformat(at) <= timedelta(minutes=self.settings.loop_minutes)
