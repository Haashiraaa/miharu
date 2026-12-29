"""Asks Docker about containers, through its own command. Only ever reads."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any

from miharu.exceptions.errors import SourceError

COMMAND_S = 20
ONE_OFF = "com.docker.compose.oneoff"  # "True" on what `docker compose run` started


@dataclass(frozen=True)
class Container:
    name: str
    status: str  # running, exited, restarting, paused, created or dead
    exit_code: int
    unhealthy: bool  # its own health check fails
    restarts: int
    policy: str  # its restart policy: no, always, unless-stopped or on-failure
    since: str
    image: str
    log_driver: str


def docker(*args: str) -> str:
    try:
        done = subprocess.run(["docker", *args], capture_output=True, text=True, errors="replace", timeout=COMMAND_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SourceError(f"docker could not be asked ({type(exc).__name__})") from None
    # inspect fails when one container has just gone, and still tells about the others
    if done.returncode and not done.stdout.strip():
        hint = "may this user use docker?" if "permission denied" in done.stderr else "is Docker running?"
        raise SourceError(f"docker could not be asked: {hint}")
    return done.stdout


def read(row: dict[str, Any]) -> Container:
    state, host = row["State"], row["HostConfig"]
    return Container(
        name=row["Name"].removeprefix("/"),
        status=state["Status"],
        exit_code=state.get("ExitCode", 0),
        unhealthy=(state.get("Health") or {}).get("Status") == "unhealthy",
        restarts=row.get("RestartCount", 0),
        policy=(host.get("RestartPolicy") or {}).get("Name") or "no",
        since=state["StartedAt"] if state["Status"] == "running" else state.get("FinishedAt", "?"),
        image=row["Config"]["Image"],
        log_driver=(host.get("LogConfig") or {}).get("Type", ""),
    )


def matches(name: str, patterns: list[str]) -> bool:
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def matching(patterns: list[str]) -> list[Container]:
    """Every container whose name matches, running or not, by name."""
    rows = (json.loads(row) for row in docker("ps", "--all", "--no-trunc", "--format", "{{json .}}").splitlines())
    ids = [row["ID"] for row in rows if any(matches(name, patterns) for name in row["Names"].split(","))]
    if not ids:
        return []
    found = [row for row in json.loads(docker("inspect", "--type", "container", *ids)) if not one_off(row)]
    return sorted((read(row) for row in found), key=lambda c: c.name)


def one_off(row: dict[str, Any]) -> bool:
    return (row["Config"].get("Labels") or {}).get(ONE_OFF) == "True"
