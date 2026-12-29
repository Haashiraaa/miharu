from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm, normal
from miharu.files import data_dir, load_json, save_json
from miharu.meters.base import Meter
from miharu.schemas import Config, Measure, NormalConfig, Problems, State
from miharu.scripts.cli import main

NOW = datetime(2026, 12, 25, 12, 30, tzinfo=UTC)
MINUTE, HOUR, DAY = timedelta(minutes=1), timedelta(hours=1), timedelta(days=1)
Make = Callable[..., Config]
Value = Callable[[datetime], float]


class Dial(Meter):
    """Shows what the test turns it to."""

    name = "dial"
    shows: Measure | None = None

    def measure(self, state: State) -> list[Measure]:
        if Dial.shows is None:
            raise OSError("broken")
        return [Dial.shows]


def _cpu(value: float) -> Measure:
    return Measure("CPU", value, "%", least=30)


def _disk(value: float) -> Measure:
    return Measure("Disk /", value, "%", least=8, almost=90, fills=True)


def _hours(days: int, value: Value) -> dict[str, float]:
    ats = [NOW - n * HOUR for n in range(1, days * 24 + 1)]
    return {normal.hour_of(at): value(at) for at in ats}


def _judge(m: Measure, known: dict[str, float], *, already: bool = False) -> Problems:
    return normal.judge(m, m.value, known, NOW, NormalConfig(), already=already)


# ---------- what is usual ----------


def test_nothing_is_unusual_before_three_days() -> None:
    assert _judge(_cpu(100), _hours(2, lambda _at: 5)) == {}
    assert _judge(_cpu(100), {}) == {}
    assert _judge(_cpu(100), _hours(4, lambda _at: 5)) == {
        "unusual:CPU": "CPU is at 100%. Usual at this time of day: 5% to 5%."
    }


def test_the_time_of_day_counts() -> None:
    backup_at_night = _hours(7, lambda at: 90 if at.hour == 3 else 10)
    assert _judge(_cpu(90), backup_at_night)
    backup_at_noon = _hours(7, lambda at: 90 if at.hour == 12 else 10)
    assert _judge(_cpu(90), backup_at_noon) == {}


def test_one_odd_day_does_not_make_it_usual_but_two_do() -> None:
    assert _judge(_cpu(90), _hours(7, lambda at: 90 if at.day == 22 else 10))
    assert _judge(_cpu(90), _hours(7, lambda at: 90 if at.day in (22, 23) else 10)) == {}


def test_a_small_difference_is_nothing_and_an_edge_does_not_flicker() -> None:
    known = _hours(7, lambda _at: 10)
    assert _judge(_cpu(39), known) == {}
    assert _judge(_cpu(39), known, already=True)
    assert _judge(_cpu(24), known, already=True) == {}


@pytest.mark.parametrize(
    ("tell", "value", "told"), [("both", 0, True), ("low", 0, True), ("high", 0, False), ("low", 900, False)]
)
def test_too_few_can_be_a_problem_too(tell: str, value: float, told: bool) -> None:
    m = Measure("Orders", value, least=5, share=0.5, tell=tell)  # type: ignore[arg-type]
    assert bool(_judge(m, _hours(7, lambda _at: 100))) is told


# ---------- disks ----------


def test_a_disk_that_is_almost_full_is_told_from_the_first_day() -> None:
    assert _judge(_disk(93), {}) == {"almost:Disk /": "Disk / is almost full: 93%."}


def test_when_a_disk_will_be_full() -> None:
    since = lambda at: (NOW - at) / DAY  # noqa: E731
    growing = _hours(7, lambda at: 81 - 7 * since(at))
    assert _judge(_disk(81), growing) == {
        "filling:Disk /": "Disk / will be full in about 3 days: it is at 81% and grows by 7% a day."
    }
    assert _judge(_disk(81), _hours(7, lambda at: 81 - 2 * since(at))) == {}  # over a week left
    jumped_and_stopped = _hours(7, lambda at: 81 if since(at) < 0.9 else 74)
    assert "filling:Disk /" not in _judge(_disk(81), jumped_and_stopped)
    emptied_every_night = _hours(7, lambda at: 60 + at.hour)
    assert _judge(_disk(72.5), emptied_every_night) == {}


# ---------- every minute ----------


@pytest.fixture
def check(tmp_path: Path) -> normal.Normal:
    Dial.shows = _cpu(10)
    return normal.Normal(NormalConfig(), [Dial()], tmp_path / "normal.json", 14)


def test_it_has_to_last_and_one_odd_look_says_nothing(check: normal.Normal) -> None:
    save_json(check.path, {"CPU": _hours(7, lambda _at: 10)})
    state: State = {}
    told = []
    for n in range(40):
        Dial.shows = _cpu(100 if n == 5 or 15 <= n < 30 else 10)
        if check.run([], state, NOW + n * MINUTE):
            told.append(n)
    assert told[0] == 19 and told[-1] <= 36 and told == list(range(told[0], told[-1] + 1))


def test_an_hour_is_kept_as_its_average_and_old_ones_go(check: normal.Normal) -> None:
    save_json(check.path, {"CPU": {"2026-12-01T10": 5}, "Gone": {"2026-12-01T10": 5}})
    state: State = {}
    for n in range(60):
        Dial.shows = _cpu(10 if n % 2 else 20)
        check.run([], state, NOW - 30 * MINUTE + n * MINUTE)
    check.run([], state, NOW + 30 * MINUTE)
    assert load_json(check.path) == {"CPU": {"2026-12-25T12": 15}}


def test_a_broken_meter_is_said_and_stops_nothing(check: normal.Normal) -> None:
    Dial.shows = None
    assert check.run([], {}, NOW) == {"failed:0": "The dial meter does not work: OSError."}


def test_a_quiet_server_stays_quiet_and_a_real_problem_is_told(check: normal.Normal) -> None:
    """Twelve days of a day's ups and downs with noise and short peaks, then a stuck process."""
    chance = random.Random(1)
    state: State = {}
    start, told = NOW - 12 * DAY, []

    def busy(at: datetime) -> float:
        peak = 60 if chance.random() < 0.03 else 0
        return min(100, max(0, (25 if 8 <= at.hour < 20 else 8) + chance.gauss(0, 6) + peak))

    for n in range(12 * 24 * 60):
        Dial.shows = _cpu(busy(start + n * MINUTE))
        if check.run([], state, start + n * MINUTE):
            told.append(n)
    assert told == []
    Dial.shows = _cpu(98)
    found = [check.run([], state, NOW + n * MINUTE) for n in range(15)]
    assert "unusual:CPU" in found[-1]


# ---------- in the alarm ----------


def test_it_is_part_of_the_alarm_and_can_be_shown(
    make_config: Make, own_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Dial.shows = _disk(95)
    config = make_config(checks=[], normal={}, meters=[{"name": "dial"}])
    now = datetime.now(UTC)
    for n in range(10):
        alarm.run(config, data_dir() / "alarm.json", now + n * MINUTE)
    toml = own_folder / "miharu.toml"
    toml.write_text('name = "Shop"\nservices = ["shop-*"]\n')
    assert main(["check", "normal"]) == 1
    toml.write_text('name = "Shop"\nservices = ["shop-*"]\n[normal]\n')
    assert main(["check", "normal"]) == 0
    assert "Disk /: 95 (still learning)" in capsys.readouterr().out


def test_an_http_check_gets_its_answer_time_measured(make_config: Make) -> None:
    config = make_config(checks=[{"name": "http", "settings": {"url": "http://127.0.0.1:1/x"}}], normal={})
    assert [m.name for m in normal.meters(config)] == ["disk", "memory", "cpu", "http"]
