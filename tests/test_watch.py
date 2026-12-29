from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm, watch
from miharu.exceptions.errors import SourceError
from miharu.files import data_dir, load_json, save_json
from miharu.schemas import Config, LogLine
from miharu.sources.base import Source
from tests.conftest import Outbox

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
CLAIM = "[ERROR] claim failed for order=812 of a@b.com"
Make = Callable[..., Config]


class Written(Source):
    """A journal that holds what the test puts in it. Uses the `since` every source gets."""

    name = "written"
    lines: list[LogLine] = []
    works = True

    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        if not Written.works:
            raise SourceError("no journal")
        yield from (line for line in Written.lines if line.at.date() == day)


def _log(message: str, at: datetime, times: int = 1, service: str = "shop-worker") -> None:
    Written.lines += [LogLine(at + timedelta(milliseconds=n), service, message) for n in range(times)]


def _save_day(days_ago: int, **counts: int) -> None:
    day = (NOW - timedelta(days=days_ago)).date().isoformat()
    folder = data_dir() / "digest" / day
    folder.mkdir(parents=True)
    issues = {f"shop-worker: {kind.replace('_', ' ')}": {"level": "ERROR", "count": n} for kind, n in counts.items()}
    save_json(folder / "summary.json", {"day": day, "issues": issues})


@pytest.fixture
def look(make_config: Make, outbox: type[Outbox]) -> Callable[..., bool]:
    Written.lines, Written.works = [], True

    def go(at: datetime, **rules: object) -> bool:
        config = make_config(source={"name": "written"}, checks=[], watch=rules)
        assert config.watch
        return watch.run(config, config.watch, at)

    return go


Look = Callable[..., bool]


def test_a_new_error_is_told_at_once_cleaned_and_only_once(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    _log(CLAIM, NOW + 10 * timedelta(seconds=1), times=3)
    _log("[INFO] fine", NOW + 20 * timedelta(seconds=1))
    _log("[WARNING] slow", NOW + 20 * timedelta(seconds=1))
    look(NOW + MINUTE)
    subject, body = outbox.messages[0]
    assert subject == "[Shop] New problem in the logs"
    assert body == (
        "Never seen before in the saved days:\n"
        "- shop-worker, x3 since 12:00 UTC: [ERROR] claim failed for order=812 of <email>"
    )
    _log("[ERROR] claim failed for order=9 of c@d.com", NOW + 30 * MINUTE)
    look(NOW + 31 * MINUTE)
    assert len(outbox.messages) == 1


def test_the_first_run_learns_without_a_word(look: Look, outbox: type[Outbox]) -> None:
    _save_day(3, claim_failed=2)
    _log("[ERROR] timeout", NOW - timedelta(hours=5))
    look(NOW)
    _log("[ERROR] claim failed", NOW + timedelta(seconds=5))
    _log("[ERROR] timeout", NOW + timedelta(seconds=5))
    look(NOW + MINUTE)
    assert outbox.messages == []


def test_what_comes_up_soon_after_waits_and_comes_together(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    for n, word in enumerate(("one", "two", "three"), 1):
        _log(f"[ERROR] {word}", NOW + n * MINUTE)
        look(NOW + n * MINUTE)
    assert len(outbox.messages) == 1
    look(NOW + 16 * MINUTE)
    subject, body = outbox.messages[1]
    assert subject == "[Shop] 2 new problems in the logs" and "two" in body and "three" in body


def test_a_message_that_did_not_get_out_is_kept(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    _log(CLAIM, NOW + MINUTE)
    outbox.works = False
    assert look(NOW + MINUTE) is False
    outbox.works = True
    assert look(NOW + 2 * MINUTE) is True
    assert len(outbox.messages) == 1


def test_warnings_only_when_asked_for(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    _log("[WARNING] slow", NOW + MINUTE)
    look(NOW + MINUTE)
    assert outbox.messages == []
    _log("[WARNING] late", NOW + 2 * MINUTE)
    look(NOW + 2 * MINUTE, warnings=True)
    assert "late" in outbox.messages[0][1]


def test_far_more_than_usual_is_told_once_a_day(look: Look, outbox: type[Outbox]) -> None:
    for n in (1, 2, 3):
        _save_day(n, timeout=6)
    look(NOW)
    for n in range(1, 11):
        _log("[ERROR] timeout", NOW + n * MINUTE, times=5)
        look(NOW + n * MINUTE)
    assert outbox.messages == [
        (
            "[Shop] Far more errors than usual",
            "Far more often than usual:\n- shop-worker, x20 in an hour, usually about 6.0 a day: [ERROR] timeout",
        )
    ]


def test_as_many_as_usual_or_too_few_saved_days_is_no_jump(look: Look, outbox: type[Outbox]) -> None:
    for n in (1, 2, 3):
        _save_day(n, timeout=50)
    _save_day(4, rare=1)
    look(NOW)
    _log("[ERROR] timeout", NOW + MINUTE, times=60)
    look(NOW + MINUTE)
    for folder in list((data_dir() / "digest").iterdir())[:2]:
        (folder / "summary.json").unlink()
    _log("[ERROR] rare", NOW + 2 * MINUTE, times=99)
    look(NOW + 2 * MINUTE)
    assert outbox.messages == []


def test_an_hour_is_an_hour(look: Look, outbox: type[Outbox]) -> None:
    for n in (1, 2, 3):
        _save_day(n, timeout=1)
    look(NOW)
    _log("[ERROR] timeout", NOW + MINUTE, times=15)
    look(NOW + MINUTE)
    _log("[ERROR] timeout", NOW + 70 * MINUTE, times=15)
    look(NOW + 70 * MINUTE)
    assert outbox.messages == []


def test_a_kind_gone_for_longer_than_the_saved_days_is_new_again(look: Look, outbox: type[Outbox]) -> None:
    _log("[ERROR] timeout", NOW - MINUTE)
    look(NOW)
    later = NOW + timedelta(days=16)
    look(later)
    _log("[ERROR] timeout", later + MINUTE)
    look(later + MINUTE)
    assert len(outbox.messages) == 1


def test_a_long_pause_is_left_to_the_summary(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    _log("[ERROR] long over", NOW + MINUTE)
    look(NOW + timedelta(hours=3))
    assert outbox.messages == []


def test_a_flood_is_cut_and_never_left_behind(
    look: Look, outbox: type[Outbox], monkeypatch: pytest.MonkeyPatch
) -> None:
    look(NOW)
    monkeypatch.setattr(watch, "READ_S", -1)
    monkeypatch.setattr(watch, "MAX_KINDS", 1)
    _log("[ERROR] first", NOW + timedelta(seconds=1))
    _log("[ERROR] second", NOW + timedelta(seconds=2))
    look(NOW + MINUTE)
    state = load_json(watch.state_file())
    assert state and state["at"] == (NOW + MINUTE).isoformat()
    assert "first" in outbox.messages[0][1] and "second" not in outbox.messages[0][1]


def test_many_kinds_make_one_short_message(look: Look, outbox: type[Outbox]) -> None:
    look(NOW)
    for word in "abcdefghij":
        _log(f"[ERROR] kind {word}", NOW + MINUTE)
    look(NOW + MINUTE)
    subject, body = outbox.messages[0]
    assert "10 new problems" in subject and body.endswith("- and 2 more kinds")


def test_logs_that_cannot_be_read_are_a_problem_for_the_alarm(
    look: Look, make_config: Make, tmp_path: Path
) -> None:
    config = make_config(checks=[], watch={})
    look(NOW)
    Written.works = False
    look(NOW + MINUTE)
    assert alarm.look(config, {}, NOW) == {}
    look(NOW + 2 * MINUTE)
    assert "can't be read" in alarm.look(config, {}, NOW)["log-watch/failed"]
    Written.works = True
    _log(CLAIM, NOW + MINUTE)
    look(NOW + 3 * MINUTE)
    assert alarm.look(config, {}, NOW) == {}


def test_a_run_that_was_stopped_halfway_counts_as_failed(
    look: Look, monkeypatch: pytest.MonkeyPatch
) -> None:
    def killed(*_: object) -> None:
        raise SystemExit

    monkeypatch.setattr(watch, "read", killed)
    with pytest.raises(SystemExit):
        look(NOW)
    state = load_json(watch.state_file())
    assert state and state["failed"] == 1


def test_off_unless_it_is_in_the_settings(make_config: Make) -> None:
    assert make_config().watch is None
