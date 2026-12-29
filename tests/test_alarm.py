from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm
from miharu.checks.base import Check
from miharu.schemas import Config, Problems, State
from tests.conftest import Outbox

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
DOWN: Problems = {"api": "The API is down."}


class Scripted(Check):
    """Finds what the test says it finds, or breaks on None."""

    name = "scripted"
    found: Problems | None = {}

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        if Scripted.found is None:
            raise OSError("cannot look")
        return dict(Scripted.found)


Runs = Callable[..., None]


@pytest.fixture
def runs(make_config: Callable[..., Config], tmp_path: Path, outbox: type[Outbox]) -> Runs:
    config = make_config(checks=[{"name": "scripted"}])

    def go(*each: Problems | None, start: datetime = NOW) -> None:
        for n, found in enumerate(each):
            Scripted.found = found
            alarm.run(config, tmp_path / "alarm.json", start + n * MINUTE)

    return go


def _subjects(outbox: type[Outbox]) -> list[str]:
    return [subject for subject, _ in outbox.messages]


def test_a_restart_during_a_deploy_is_not_an_alarm(runs: Runs, outbox: type[Outbox]) -> None:
    runs(DOWN, DOWN, {}, DOWN, DOWN, {})
    assert outbox.messages == []


def test_told_once_on_the_third_look_then_when_it_is_over(runs: Runs, outbox: type[Outbox]) -> None:
    runs(*[DOWN] * 6, {}, {})
    assert _subjects(outbox) == ["[Shop] Something has stopped working", "[Shop] Working again"]
    assert outbox.messages[0][1] == "- The API is down. (for 2 min)"


def test_reminded_while_it_lasts(runs: Runs, outbox: type[Outbox]) -> None:
    runs(*[DOWN] * 3)
    runs(DOWN, DOWN, start=NOW + timedelta(hours=7))
    assert len(outbox.messages) == 2


def test_a_message_that_did_not_get_out_is_tried_again(runs: Runs, outbox: type[Outbox]) -> None:
    outbox.works = False
    runs(*[DOWN] * 4)
    outbox.works = True
    runs(DOWN, DOWN, start=NOW + 4 * MINUTE)
    assert len(outbox.messages) == 1
    outbox.works = False
    runs({}, start=NOW + 6 * MINUTE)
    outbox.works = True
    runs({}, {}, start=NOW + 7 * MINUTE)
    assert _subjects(outbox)[1:] == ["[Shop] Working again"]


def test_one_over_while_another_starts_is_one_message(runs: Runs, outbox: type[Outbox]) -> None:
    other: Problems = {"db": "The database is down."}
    runs(*[DOWN] * 3, {**DOWN, **other}, {**DOWN, **other}, other)
    subject, body = outbox.messages[1]
    assert subject == "[Shop] Something has stopped working"
    assert body == "- The database is down. (for 2 min)\n\nWorking again:\n- The API is down."


def test_not_being_able_to_look_is_a_problem_and_not_a_recovery(
    runs: Runs, outbox: type[Outbox]
) -> None:
    runs(*[DOWN] * 3, None, None, None)
    assert _subjects(outbox) == ["[Shop] Something has stopped working"] * 2
    assert outbox.messages[1][1] == "- The scripted check itself fails (OSError). (for 2 min)"


def test_a_damaged_state_file_does_not_stop_it(
    runs: Runs, outbox: type[Outbox], tmp_path: Path
) -> None:
    (tmp_path / "alarm.json").write_text("{half")
    runs(*[DOWN] * 3)
    assert len(outbox.messages) == 1


def test_a_number_that_is_not_normal_has_not_stopped_working() -> None:
    assert alarm.subject(["normal/unusual:CPU"], []) == "Something is not normal"
    assert alarm.subject(["normal/unusual:CPU", "systemd/down:a"], []) == "Something has stopped working"
    assert alarm.subject([], ["normal/unusual:CPU"]) == "Back to normal"
    assert alarm.subject([], ["systemd/down:a"]) == "Working again"
