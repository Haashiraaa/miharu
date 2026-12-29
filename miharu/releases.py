"""Notices when a new release of the app is put on the server, and says which problems came after one.

Every minute, with the alarm, a command of yours prints the version that is there. When it is another
one than before, that moment is kept in <data>/releases.json. That a problem came after a release
does not prove that the release caused it, so the messages only say how long after.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from miharu.checks.base import Check
from miharu.files import data_dir, load_json, save_json
from miharu.schemas import Config, Problems, ReleasesConfig, State
from miharu.sections.base import Section

KEPT = 100  # releases remembered
SHOWN = 5  # to the AI
LONGEST = 60  # characters of a version
COMMAND_S = 10
LATE = timedelta(seconds=90)  # a release is noticed up to a minute after it is there


def state_file() -> Path:
    return data_dir() / "releases.json"


def known() -> list[dict[str, str]]:
    """Each with its `version` and `at`, the newest last."""
    return (load_json(state_file()) or {}).get("releases", [])


# ---------- noticing one ----------


def read_version(command: list[str]) -> str:
    done = subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=COMMAND_S
    )
    version = " ".join(done.stdout.split())[:LONGEST]
    if done.returncode or not version:
        raise ValueError(f"exit code {done.returncode}")
    return version


def note(version: str, now: datetime) -> None:
    """The first version ever seen is no release: nobody knows when it came."""
    saved = load_json(state_file()) or {}
    before = saved.get("version")
    if version == before:
        return
    found = saved.get("releases", [])
    if before is not None:
        found = [*found, {"version": version, "at": now.isoformat()}][-KEPT:]
    save_json(state_file(), {"version": version, "releases": found})


class ReleaseWatch(Check):
    """Added to the alarm by itself when [releases] is there."""

    name = "releases"
    settings_model = ReleasesConfig
    settings: ReleasesConfig

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        try:
            note(read_version(self.settings.version), now)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            why = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            return {"version": f"The command in [releases] prints no version ({why}), so releases are not noticed."}
        return {}


# ---------- linking to one ----------


def in_words(passed: timedelta) -> str:
    minutes = round(passed.total_seconds() / 60)
    if minutes < 2:
        return "right"
    if minutes < 120:
        return f"{minutes} minutes"
    return f"{round(minutes / 60)} hours"


def after(config: Config, at: datetime) -> str:
    """Such as "4 minutes after 1.80 was released", for something that began at `at`. Empty when
    no release came shortly before."""
    if not config.releases:
        return ""
    for release in reversed(known()):
        passed = at - datetime.fromisoformat(release["at"])
        if passed > timedelta(hours=config.releases.hours):
            return ""
        if passed >= -LATE:
            return f"{in_words(passed)} after {release['version']} was released"
    return ""


def releases_text() -> str:
    rows = [f"{datetime.fromisoformat(r['at']):%Y-%m-%d %H:%M}: {r['version']}" for r in known()[-SHOWN:]]
    return "\n".join(rows) or "none seen yet"


# ---------- in the daily summary ----------


class ReleasesOfDay(Section):
    """Added to the summary by itself when [releases] is there."""

    name = "releases"

    def data(self, day: date) -> Any:  # noqa: ANN401
        ats = [(datetime.fromisoformat(r["at"]).astimezone(UTC), r["version"]) for r in known()]
        return [f"{version} at {at:%H:%M}" for at, version in ats if at.date() == day]

    def render(self, today: list[str], before: list[Any]) -> list[str]:
        return [f"Releases: {', '.join(today)}"] if today else []
