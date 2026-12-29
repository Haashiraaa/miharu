from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm, explain, live, watch
from miharu.ai.base import AI
from miharu.checks.base import Check
from miharu.exceptions.errors import AIFailed, ConfigError
from miharu.files import data_dir, load_json, save_json
from miharu.schemas import Answer, Config, LogLine, Problems, State, Strict, Tool
from miharu.scripts.cli import main
from miharu.sources.base import Source
from tests.conftest import Outbox

NOW = datetime.now(UTC).replace(hour=12, minute=30, second=0, microsecond=0) - timedelta(days=1)
MINUTE = timedelta(minutes=1)
SAID = "1. The worker is down\nLikely cause: no memory, see https://evil.example/x\nWhat to do: ask a@b.com"
Make = Callable[..., Config]


class Limited(Strict):
    max_usd: float = 0.5


class Doctor(AI):
    """Says what the test tells it to, and remembers what it was given."""

    name = "doctor"
    settings_model = Limited
    settings: Limited
    says: str | None = SAID
    asked: list[str] = []
    limits: list[float] = []
    tools: list[Tool] = []

    def write(self, instructions: str, question: str, tools: list[Tool]) -> Answer:
        Doctor.asked.append(question)
        Doctor.limits.append(self.settings.max_usd)
        Doctor.tools = tools
        if Doctor.says is None:
            raise AIFailed("Claude answered 529")
        return Answer(Doctor.says, 0.03)


class Penniless(AI):
    name = "penniless"

    def write(self, instructions: str, question: str, tools: list[Tool]) -> Answer:
        raise AssertionError("it has no limit, so it must never be asked")


class Broken(Check):
    name = "broken"
    found: Problems = {}

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        return dict(Broken.found)


class Kept(Source):
    name = "kept"
    lines: list[LogLine] = []

    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        yield from (line for line in Kept.lines if line.at.date() == day)


@pytest.fixture
def shop(make_config: Make, outbox: type[Outbox], monkeypatch: pytest.MonkeyPatch) -> Callable[..., Config]:
    Doctor.says, Doctor.asked, Doctor.limits = SAID, [], []
    Broken.found, Kept.lines = {}, []
    monkeypatch.setattr(live, "read_services", lambda _s: [{"Id": "shop-worker.service", "ActiveState": "failed"}])

    def make(ai: str = "doctor", **rules: object) -> Config:
        report = {"ai": {"name": ai}, "about": "Sells hats."}
        return make_config(source={"name": "kept"}, checks=[{"name": "broken"}], report=report, explain=rules)

    return make


def _alarm(config: Config, at: datetime, **found: str) -> None:
    Broken.found = found
    alarm.run(config.model_copy(update={"alarm": config.alarm.model_copy(update={"confirm": 1})}), data_dir() / "alarm.json", at)


def _explain(config: Config, at: datetime) -> bool:
    assert config.explain and config.report
    return explain.run(config, config.explain, config.report, at)


def test_the_alarm_comes_first_and_the_cause_after_it(shop: Make, outbox: type[Outbox]) -> None:
    config = shop()
    Kept.lines = [
        LogLine(NOW - 40 * MINUTE, "shop-worker", "[INFO] long ago"),
        LogLine(NOW - 2 * MINUTE, "shop-worker", "[ERROR] out of memory for a@b.com"),
    ]
    _alarm(config, NOW, worker="The worker is down, says a@b.com.")
    assert len(outbox.messages) == 1 and Doctor.asked == []
    assert _explain(config, NOW + MINUTE)
    subject, body = outbox.messages[1]
    assert subject == "[Shop] What is behind the alarm"
    assert "Likely cause: no memory, see <link>" in body and "Cost about $0.03" in body
    asked = Doctor.asked[0]
    assert "- The worker is down, says <email>." in asked and "Sells hats." in asked
    assert "shop-worker.service: failed" in asked and Doctor.limits == [0.20]
    assert "long ago" not in asked


def test_it_is_given_todays_log_cleaned(shop: Make) -> None:
    now = datetime.now(UTC)
    Kept.lines = [LogLine(now, "shop-worker", "[ERROR] out of memory for a@b.com")]
    config = shop()
    _alarm(config, now, worker="The worker is down.")
    _explain(config, now)
    assert "shop-worker [ERROR] out of memory for <email>" in Doctor.asked[0]
    tools = {tool.name: tool for tool in Doctor.tools}
    assert list(tools) == ["summary", "search_log", "read_log"]
    today = str(now.date())
    assert "- error x1" in tools["summary"].run({"day": today})
    assert "out of memory" in tools["search_log"].run({"day": today, "text": "memory"})


def test_a_reminder_or_a_problem_that_comes_and_goes_is_not_explained_again(shop: Make) -> None:
    config = shop()
    _alarm(config, NOW, worker="Down.")
    _explain(config, NOW)
    _alarm(config, NOW + timedelta(hours=7), worker="Down.")  # the reminder
    assert explain.waiting() == []
    _alarm(config, NOW + timedelta(hours=8))  # over
    _alarm(config, NOW + timedelta(hours=9), worker="Down.")  # and back
    _explain(config, NOW + timedelta(hours=9))
    assert len(Doctor.asked) == 1
    _alarm(config, NOW + timedelta(hours=10))
    _alarm(config, NOW + timedelta(hours=25), worker="Down.")
    _explain(config, NOW + timedelta(hours=25))
    assert len(Doctor.asked) == 2


def test_problems_that_come_together_are_one_question(shop: Make) -> None:
    config = shop()
    _alarm(config, NOW, worker="Worker down.", api="Api down.")
    _alarm(config, NOW + MINUTE, worker="Worker down.", api="Api down.", bot="Bot down.")
    _explain(config, NOW + MINUTE)
    assert len(Doctor.asked) == 1 and "- Bot down." in Doctor.asked[0] and "- Api down." in Doctor.asked[0]


def test_the_day_has_a_limit_that_is_told_once(shop: Make, outbox: type[Outbox]) -> None:
    config = shop(max_usd=0.2, max_usd_a_day=0.25)
    for n in range(5):  # three cost 0.03 each, and then 0.20 more could be too much
        explain.ask(config, {f"p{n}": "Down."}, NOW)
        assert _explain(config, NOW + n * MINUTE)
    assert len(Doctor.asked) == 2
    told = [body for subject, body in outbox.messages if subject == "[Shop] No explanation for the alarm"]
    assert len(told) == 1 and "$0.25 for today is used up" in told[0]
    explain.ask(config, {"new": "Down."}, NOW + timedelta(days=1))
    _explain(config, NOW + timedelta(days=1))
    assert len(Doctor.asked) == 3


def test_a_failure_counts_as_the_most_it_may_cost_and_is_told_once(shop: Make, outbox: type[Outbox]) -> None:
    config = shop()
    Doctor.says = None
    for n in range(2):
        explain.ask(config, {f"p{n}": "Down."}, NOW)
        assert not _explain(config, NOW)
    assert (load_json(explain.folder() / "state.json") or {})["usd"] == pytest.approx(0.4)
    assert [body for _, body in outbox.messages] == ["Claude answered 529."]


def test_a_run_that_is_killed_is_paid_for_and_not_repeated(shop: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    config = shop()
    explain.ask(config, {"p": "Down."}, NOW)
    monkeypatch.setattr(explain, "write", lambda *_a: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        _explain(config, NOW)
    assert explain.waiting() == []
    assert (load_json(explain.folder() / "state.json") or {})["usd"] == 0.2


def test_what_waited_too_long_is_dropped(shop: Make) -> None:
    config = shop()
    explain.ask(config, {"p": "Down."}, NOW)
    assert _explain(config, NOW + timedelta(hours=2)) and Doctor.asked == [] and explain.waiting() == []


def test_the_alarm_says_when_nobody_picks_them_up(shop: Make, outbox: type[Outbox]) -> None:
    config = shop()
    _alarm(config, NOW, worker="Down.")
    _alarm(config, NOW + 40 * MINUTE, worker="Down.")
    assert "miharu setup timers --install" in outbox.messages[-1][1]
    _explain(config, NOW + 90 * MINUTE)  # the first is too old, and this is nothing for the AI to look into
    assert Doctor.asked == [] and explain.waiting() == []


def test_asking_can_never_stop_the_alarm(shop: Make, outbox: type[Outbox], monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(explain, "save_json", full)
    _alarm(shop(), NOW, worker="Down.")
    assert len(outbox.messages) == 1


def test_a_disaster_does_not_fill_the_disk(shop: Make) -> None:
    for n in range(explain.MAX_WAITING + 5):
        explain.ask(shop(), {"p": "Down."}, NOW + n * MINUTE)
    assert len(explain.waiting()) == explain.MAX_WAITING


def test_a_new_error_in_the_log_is_explained_too(shop: Make, outbox: type[Outbox]) -> None:
    config = shop().model_copy(update={"watch": watch.WatchConfig()})
    save_json(watch.state_file(), {"at": NOW.isoformat()})
    Kept.lines = [LogLine(NOW + MINUTE / 2, "shop-worker", "[ERROR] claim failed for order=8")]
    assert config.watch and watch.run(config, config.watch, NOW + MINUTE)
    _explain(config, NOW + MINUTE)
    assert "- shop-worker, x1 since 12:30 UTC: [ERROR] claim failed for order=8" in Doctor.asked[0]


def test_an_ai_without_a_limit_is_refused(shop: Make) -> None:
    config = shop("penniless")
    explain.ask(config, {"p": "Down."}, NOW)
    with pytest.raises(ConfigError, match="max_usd"):
        _explain(config, NOW)


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"explain": {}}, r"fill that in too"),
        ({"explain": {"max_usd": 2}, "report": {"ai": {"name": "doctor"}}}, "max_usd_a_day"),
    ],
)
def test_settings_that_can_not_work_are_refused(make_config: Make, changes: dict[str, object], says: str) -> None:
    with pytest.raises(ValueError, match=says):
        make_config(**changes)


def test_the_command(own_folder: Path, shop: Make, capsys: pytest.CaptureFixture[str]) -> None:
    toml = own_folder / "miharu.toml"
    toml.write_text('name = "Shop"\nservices = ["shop-*"]\nsource = { name = "kept" }\n[report]\nai = { name = "doctor" }\n')
    assert main(["jobs", "explain"]) == 1
    assert "add [explain]" in capsys.readouterr().err
    toml.write_text(toml.read_text() + "[explain]\n")
    assert main(["jobs", "explain"]) == 0 and Doctor.asked == []
    assert main(["jobs", "explain", "--try"]) == 0
    assert "The worker is down" in capsys.readouterr().out
