from __future__ import annotations

import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from miharu.checks import systemd as s
from miharu.schemas import State

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
MINUTE = timedelta(minutes=1)


def _unit(name: str = "shop-api", **changes: str) -> dict[str, str]:
    base = {"Id": f"{name}.service", "ActiveState": "active", "SubState": "running"}
    return {**base, "UnitFileState": "enabled", "Type": "simple", "NRestarts": "0", **changes}


def test_systemctl_is_asked_and_read(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[list[str]] = []

    def run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        asked.append(cmd)
        out = "Id=shop-api.service\nActiveState=failed\nUnitFileState=enabled\n\nId=shop-x.service\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=out)

    monkeypatch.setattr(s.subprocess, "run", run)
    problems = s.Systemd().run(["shop-*.service"], {}, NOW)
    assert asked[0][:3] == ["systemctl", "show", "shop-*.service"]
    assert list(problems) == ["down:shop-api.service"]


def test_only_enabled_long_running_services_are_watched() -> None:
    units = [_unit(), _unit("shop-b", UnitFileState="disabled"), _unit("shop-c", Type="oneshot")]
    assert [u["Id"] for u in s.watched(units)] == ["shop-api.service"]


@pytest.mark.parametrize("state", ["inactive", "failed", "activating", "deactivating"])
def test_anything_but_running_is_a_problem(state: str) -> None:
    assert "down:shop-api.service" in s.stopped([_unit(ActiveState=state)])


def test_a_running_service_is_fine() -> None:
    assert s.stopped([_unit()]) == {}


def test_nothing_to_watch_is_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s, "read_services", lambda _s: [])
    assert "none" in s.Systemd().run(["shop-*.service"], {}, NOW)


def test_a_crash_loop_is_seen_even_when_each_look_finds_it_running() -> None:
    state: State = {}
    check = s.Systemd()
    found = [check.loops([_unit(NRestarts=str(n))], state, NOW + n * MINUTE) for n in range(4)]
    assert found[:3] == [{}, {}, {}]
    assert "3 restarts" in "".join(found[3].values())
    # half an hour later without another restart it is over
    assert check.loops([_unit(NRestarts="3")], state, NOW + 34 * MINUTE) == {}


def test_a_manual_start_resets_the_counter_without_an_alarm() -> None:
    state: State = {}
    check = s.Systemd()
    check.loops([_unit(NRestarts="9")], state, NOW)
    assert check.loops([_unit(NRestarts="0")], state, NOW + MINUTE) == {}
