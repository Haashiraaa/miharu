"""Every container that should run does, is healthy, and is not restarted again and again."""

from __future__ import annotations

from datetime import datetime

from miharu.checks.base import Check
from miharu.checks.systemd import crash_loops
from miharu.containers import Container, matches, matching
from miharu.schemas import Problems, State, SystemdSettings

STAYS_UP = ("always", "unless-stopped")


def wrong_with(c: Container) -> str:
    """One that did its work and ended well is fine, unless its restart policy says it stays up."""
    if c.status == "running":
        return "is running, but its health check fails" if c.unhealthy else ""
    if c.policy in STAYS_UP or c.exit_code or c.status in ("restarting", "dead", "paused"):
        return f"is not running (Docker says {c.status}, exit code {c.exit_code})"
    return ""


class Docker(Check):
    """Added to the alarm by itself when `containers` is filled in. `services` are those names."""

    name = "docker"
    settings_model = SystemdSettings
    settings: SystemdSettings

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        found = matching(services)
        problems = {f"down:{c.name}": f"{c.name} {wrong}." for c in found if (wrong := wrong_with(c))}
        for pattern in services:  # one that was removed leaves nothing behind to look at
            if not any(matches(c.name, [pattern]) for c in found):
                problems[f"none:{pattern}"] = f"No container matches {pattern}."
        return {**problems, **crash_loops({c.name: c.restarts for c in found}, state, self.settings, now)}
