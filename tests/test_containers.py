"""Docker support, with a stand-in `docker` that answers the way the real one (29.10) does."""

from __future__ import annotations

import json
import stat
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from miharu import alarm, containers, live
from miharu.checks.docker import Docker as DockerCheck
from miharu.config import load_reading_config
from miharu.connector.questions import Questions
from miharu.exceptions.errors import SourceError
from miharu.schemas import Config, LogLine
from miharu.scripts.setup import _answers as answers
from miharu.scripts.setup import timers
from miharu.sources.all import AllLogs
from miharu.sources.base import Source
from miharu.sources.docker import Docker, parse_entry

DAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
Make = Callable[..., Config]
Run = Callable[..., None]


def _row(name: str, status: str = "running", **more: Any) -> dict[str, Any]:  # noqa: ANN401
    return {
        "Name": f"/{name}",
        "RestartCount": more.get("restarts", 0),
        "State": {
            "Status": status,
            "ExitCode": more.get("code", 0),
            "StartedAt": "2026-12-24T08:00:00Z",
            "FinishedAt": "0001-01-01T00:00:00Z",
            **({"Health": {"Status": more["health"]}} if "health" in more else {}),
        },
        "HostConfig": {
            "RestartPolicy": {"Name": more.get("policy", "no")},
            "LogConfig": {"Type": more.get("driver", "json-file")},
        },
        "Config": {"Image": "shop:1.80", "Labels": more.get("labels")},
    }


@pytest.fixture
def docker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    folder = tmp_path / "bin"
    folder.mkdir()

    def runs(*rows: dict[str, Any], logs: dict[str, str] | None = None, journal: str = "") -> None:
        ps = "\n".join(json.dumps({"ID": str(n), "Names": r["Name"][1:]}) for n, r in enumerate(rows))
        (folder / "ps.txt").write_text(ps)
        (folder / "inspect.txt").write_text(json.dumps(rows))
        (folder / "journal.txt").write_text(journal)
        for name, text in (logs or {}).items():
            (folder / f"{name}.log").write_text(text)
        script = f'cd {folder}\necho "$@" >> asked.txt\nfor last; do :; done\n'
        script += 'case "$1" in ps) cat ps.txt;; inspect) cat inspect.txt;; logs) cat "$last.log" >&2 || exit 1;; esac'
        for name, text in (("docker", script), ("journalctl", f'cd {folder}; echo "$@" >> asked.txt; cat journal.txt')):
            (folder / name).write_text(f"#!/bin/sh\n{text}\n")
            (folder / name).chmod(stat.S_IRWXU)

    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    runs()
    return runs


# ---------- which containers ----------


def test_containers_are_found_by_name_and_one_off_runs_are_not_meant(docker: Run) -> None:
    docker(_row("shop-b"), _row("shop-a"), _row("shop-run-1", labels={containers.ONE_OFF: "True"}))
    assert [c.name for c in containers.matching(["shop-*"])] == ["shop-a", "shop-b"]
    assert containers.matching(["other"]) == []


@pytest.mark.parametrize(
    ("stderr", "says"), [("permission denied while", "may this user use docker"), ("no socket", "is Docker running")]
)
def test_docker_that_can_not_be_asked(docker: Run, tmp_path: Path, stderr: str, says: str) -> None:
    (tmp_path / "bin/docker").write_text(f"#!/bin/sh\necho '{stderr}' >&2\nexit 1\n")
    with pytest.raises(SourceError, match=says):
        containers.matching(["*"])


# ---------- the check ----------


@pytest.mark.parametrize(
    ("row", "says"),
    [
        (_row("shop"), ""),
        (_row("shop", health="starting"), ""),
        (_row("shop", health="unhealthy"), "health check fails"),
        (_row("shop", "exited", code=0), ""),  # did its work
        (_row("shop", "exited", code=1), "exit code 1"),
        (_row("shop", "exited", code=0, policy="unless-stopped"), "Docker says exited"),
        (_row("shop", "restarting", policy="always"), "Docker says restarting"),
        (_row("shop", "created"), ""),
    ],
)
def test_what_is_wrong(docker: Run, row: dict[str, Any], says: str) -> None:
    docker(row)
    found = DockerCheck().run(["shop"], {}, NOW)
    assert says in "".join(found.values()) and bool(found) is bool(says)


def test_a_container_that_is_gone_and_one_that_keeps_crashing(docker: Run) -> None:
    state: dict[str, Any] = {}
    found: dict[str, str] = {}
    for n in range(4):
        docker(_row("shop-a", restarts=n))
        found = DockerCheck().run(["shop-*", "db"], state, NOW + timedelta(minutes=n))
    assert found == {
        "none:db": "No container matches db.",
        "loop:shop-a": "shop-a keeps crashing: 3 restarts in the last 15 minutes.",
    }


def test_the_alarm_looks_at_containers_by_itself(docker: Run, make_config: Make) -> None:
    config = make_config(services=[], containers=["shop"])
    assert alarm.look(config, {}, NOW) == {"docker/none:shop": "No container matches shop."}


def test_nothing_to_watch_is_refused(make_config: Make) -> None:
    with pytest.raises(ValueError, match="say what to watch"):
        make_config(services=[])
    with pytest.raises(ValueError, match="container name"):
        make_config(containers=["--all"])


# ---------- the logs ----------

A = """\
2026-12-23T23:59:59.999999999Z too early
2026-12-24T09:00:01.123456789Z \x1b[32m[INFO]\x1b[0m hi
2026-12-24T09:00:03.000000000Z [ERROR] pay failed

not a line
2026-12-25T00:00:00.000000000Z too late
"""
B = "2026-12-24T09:00:02.000000000Z between\n"


def test_logs_are_one_story_in_order(docker: Run, tmp_path: Path) -> None:
    docker(_row("shop-a"), _row("shop-b"), _row("quiet", driver="none"), logs={"shop-a": A, "shop-b": B})
    found = [(line.service, line.message) for line in Docker().read(DAY, ["shop-*", "quiet"])]
    assert found == [("shop-a", "[INFO] hi"), ("shop-b", "between"), ("shop-a", "[ERROR] pay failed")]
    asked = (tmp_path / "bin/asked.txt").read_text()
    assert "logs --timestamps --since 2026-12-24T00:00:00+00:00 --until 2026-12-25T00:00:00+00:00 shop-a" in asked
    late = Docker().since(datetime(2026, 12, 24, 9, 0, 2, tzinfo=UTC), NOW, ["shop-a", "shop-b"])
    assert next(late).message == "[ERROR] pay failed"


def test_a_log_kept_in_the_journal_is_read_there(docker: Run, tmp_path: Path) -> None:
    at = str(int(NOW.timestamp() * 1_000_000))
    entry = {"__REALTIME_TIMESTAMP": at, "CONTAINER_NAME": "shop-a", "_SYSTEMD_UNIT": "docker.service"}
    docker(_row("shop-a", driver="journald"), journal=json.dumps({**entry, "MESSAGE": "hi"}) + "\n")
    assert list(Docker().read(DAY, ["shop-*"])) == [LogLine(NOW, "shop-a", "hi")]
    assert "CONTAINER_NAME=shop-a" in (tmp_path / "bin/asked.txt").read_text()
    assert parse_entry("{}") is None and parse_entry(json.dumps({**entry, "MESSAGE": None})) is None


def test_a_log_that_can_not_be_read_is_an_error(docker: Run) -> None:
    docker(_row("shop-a"))
    with pytest.raises(SourceError, match="the log of shop-a"):
        list(Docker().read(DAY, ["shop-a"]))


class Units(Source):
    name = "units"

    def read(self, day: date, services: list[str]) -> Any:  # noqa: ANN401
        assert services == ["shop-*.service"]
        yield LogLine(datetime(2026, 12, 24, 9, 0, 2, 5, tzinfo=UTC), "shop-worker", "from systemd")


def test_services_and_containers_together(docker: Run, make_config: Make) -> None:
    docker(_row("shop-a"), logs={"shop-a": A})
    config = make_config(source={"name": "units"}, containers=["shop-a"])
    assert [line.service for line in AllLogs(config).read(DAY)] == ["shop-a", "shop-worker", "shop-a"]


# ---------- what else changes ----------


def test_the_connector_never_asks_docker_and_says_so(
    docker: Run, make_config: Make, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "read_services", lambda _s: [])
    docker(_row("shop-a"), logs={"shop-a": A})
    asked = Questions(make_config(services=[], containers=["shop-*"]), tmp_path / "digest")
    today = datetime.now(UTC).date()
    for answer in (asked.services(), asked.summary(today), asked.search_log(today, "pay")):
        assert "Docker containers are not in this" in answer
    assert not (tmp_path / "bin/asked.txt").exists()
    (tmp_path / "digest" / str(DAY)).mkdir(parents=True)
    (tmp_path / "digest" / str(DAY) / "log.txt").write_text("09:00:03 shop-a [ERROR] pay failed\n")
    assert asked.search_log(DAY, "pay") == "09:00:03 shop-a [ERROR] pay failed"


def test_the_timers_may_use_docker_only_when_needed(make_config: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    def groups(config: Config) -> str:
        found = timers.units(Path("/srv/x"), Path("/bin/miharu"), "me", timers.SUMMARY_AT, config)
        return found["miharu-alarm.service"].split("SupplementaryGroups=")[1].split("\n")[0]

    monkeypatch.setattr(timers, "has_group", lambda _name: True)
    assert groups(make_config()) == "systemd-journal"
    assert groups(make_config(containers=["shop"])) == "systemd-journal docker"
    monkeypatch.setattr(timers, "has_group", lambda _name: False)
    assert groups(make_config(containers=["shop"])) == "systemd-journal"


def test_the_setup_asks_for_containers(docker: Run, own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(answers, "UNITS", own_folder)
    assert answers.ask_containers("Shop") == []  # none run: not even asked
    docker(_row("shop-a"), _row("old", "exited"))
    typed = iter(["--all", "nope*", "shop-*", "-"])
    monkeypatch.setattr("builtins.input", lambda _q: next(typed))
    # the stand-in's inspect answers for every container, so "nope*" is stopped by `docker ps`
    assert answers.ask_containers("Shop") == ["shop-*"]
    assert answers.ask_services("Shop", may_be_none=True) == []
    email = answers.EmailSettings.model_validate({"host": "h", "user": "u", "password": "p", "to": "t"})
    (own_folder / "miharu.toml").write_text(answers.settings_file("Shop", [], ["shop-*"], email))
    config = load_reading_config()
    assert (config.services, config.containers) == ([], ["shop-*"])
