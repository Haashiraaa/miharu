from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm, digest, explain, live, releases, watch
from miharu.files import data_dir
from miharu.live import Logs
from miharu.schemas import Config, LogLine, ReportConfig, WatchConfig
from tests.conftest import Outbox

NOW = datetime(2026, 12, 25, 14, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
Make = Callable[..., Config]


@pytest.fixture
def shop(make_config: Make, tmp_path: Path, outbox: type[Outbox]) -> Callable[..., Config]:
    (tmp_path / "VERSION").write_text("1.79\n")

    def make(**changes: object) -> Config:
        return make_config(checks=[], releases={"version": ["cat", str(tmp_path / "VERSION")]}, **changes)

    return make


def _look(config: Config, at: datetime) -> dict[str, str]:
    return alarm.look(config, {}, at)


def _release(config: Config, tmp_path: Path, version: str, at: datetime) -> None:
    (tmp_path / "VERSION").write_text(version)
    _look(config, at)


def test_a_change_is_a_release_and_the_first_look_is_not(shop: Make, tmp_path: Path) -> None:
    config = shop()
    _look(config, NOW)
    _look(config, NOW + MINUTE)
    assert releases.known() == []
    _release(config, tmp_path, "1.80", NOW + 2 * MINUTE)
    _look(config, NOW + 3 * MINUTE)
    _release(config, tmp_path, "1.79", NOW + 4 * MINUTE)  # going back counts too
    assert [r["version"] for r in releases.known()] == ["1.80", "1.79"]


@pytest.mark.parametrize(
    ("minutes", "says"),
    [
        (-1, "right after 1.80 was released"),  # noticed a little late
        (0, "right after 1.80 was released"),
        (4, "4 minutes after 1.80 was released"),
        (240, "4 hours after 1.80 was released"),
        (400, ""),
        (-10, ""),
    ],
)
def test_how_long_after(shop: Make, tmp_path: Path, minutes: int, says: str) -> None:
    config = shop()
    _look(config, NOW - MINUTE)
    _release(config, tmp_path, "1.80", NOW)
    assert releases.after(config, NOW + minutes * MINUTE) == says


def test_the_release_before_it_is_meant_not_a_newer_one(shop: Make, tmp_path: Path) -> None:
    config = shop()
    _look(config, NOW - MINUTE)
    _release(config, tmp_path, "1.80", NOW)
    _release(config, tmp_path, "1.81", NOW + 30 * MINUTE)
    assert "after 1.80" in releases.after(config, NOW + 20 * MINUTE)


def test_a_command_that_does_not_work_is_a_problem(make_config: Make) -> None:
    for command in (["false"], ["true"], ["/not/there"]):
        found = _look(make_config(checks=[], releases={"version": command}), NOW)
        assert list(found) == ["releases/version"] and "prints no version" in found["releases/version"]


def test_the_alarm_says_it(shop: Make, tmp_path: Path) -> None:
    config = shop()
    _look(config, NOW - MINUTE)
    _release(config, tmp_path, "1.80", NOW)
    state = {"problems": {"a": {"text": "The API is down.", "since": (NOW + 4 * MINUTE).isoformat(), "told_at": None}}}
    said = alarm.message(config, state, ["a"], [], NOW + 6 * MINUTE)
    assert said.body == "- The API is down. (for 2 min) It began 4 minutes after 1.80 was released."
    assert said.blocks[0].items[0].text == "For 2 min, began 4 minutes after 1.80 was released"


def test_a_new_error_says_it(shop: Make, tmp_path: Path, outbox: type[Outbox]) -> None:
    config, rules = shop(watch={}), WatchConfig()
    _look(config, NOW - MINUTE)
    _release(config, tmp_path, "1.80", NOW)
    line = LogLine(NOW + 4 * MINUTE, "shop-api", "[ERROR] pay failed")
    state = {"known": {}, "recent": {}, "pending": {}, "jumped": {}}
    watch.Reading(config, rules, state, NOW + 5 * MINUTE).go([line])
    assert watch.tell_pending(config, rules, state, NOW + 5 * MINUTE)
    assert "x1 since 14:04 UTC, 4 minutes after 1.80 was released: [ERROR] pay failed" in outbox.messages[0][1]


def test_the_summary_and_the_ai_get_them(shop: Make, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live, "read_services", lambda _s: [])
    config = shop(source={"name": "written"})
    _look(config, NOW - MINUTE)
    line = LogLine(NOW, "shop-api", "[INFO] hi")
    assert "Releases" not in digest.write_day(config, tmp_path / "d", NOW.date(), [line]).body
    _release(config, tmp_path, "1.80", NOW)
    assert "Releases: 1.80 at 14:00" in digest.write_day(config, tmp_path / "d", NOW.date(), [line]).body
    report = ReportConfig.model_validate({"ai": {"name": "claude"}})
    monkeypatch.setattr(explain, "log_before", lambda *_a: "")
    asked = explain.question(config, report, Logs(config, data_dir() / "digest"), {"a": "Down."}, NOW)
    assert "<releases>\n2026-12-25 14:00: 1.80\n</releases>" in asked
