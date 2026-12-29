from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from miharu import analysis, digest
from miharu.ai.base import AI
from miharu.exceptions.errors import AIFailed, ConfigError, SourceError
from miharu.schemas import Answer, Config, LogLine, Tool
from miharu.scripts.cli import main

DAY = date(2026, 12, 24)
Make = Callable[..., Config]


class Parrot(AI):
    """Says what the test tells it to, and remembers what it was asked."""

    name = "parrot"
    says: str | None = "All fine."
    asked = ""
    tools: list[str] = []

    def write(self, instructions: str, question: str, tools: list[Tool]) -> Answer:
        Parrot.asked, Parrot.tools = question, [tool.name for tool in tools]
        if Parrot.says is None:
            raise AIFailed("Claude answered 529")
        return Answer(Parrot.says, 0.071)


@pytest.fixture
def config(make_config: Make, tmp_path: Path) -> Config:
    Parrot.says = "All fine."
    config = make_config(report={"ai": {"name": "parrot"}, "about": "Sells hats.", "commands": {"disk": ["df", "-h"]}})
    line = LogLine(datetime(2026, 12, 24, 9, tzinfo=UTC), "shop-api", "[ERROR] pay failed for a@b.com")
    digest.write_day(config, tmp_path, DAY, [line])
    return config


def test_it_is_given_the_days_and_the_look_ups_and_only_clean_text(config: Config, tmp_path: Path) -> None:
    text = analysis.run(config, tmp_path, DAY)
    assert "Sells hats." in Parrot.asked and "disk runs `df -h`" in Parrot.asked
    assert "pay failed for <email>" in Parrot.asked and "a@b.com" not in Parrot.asked
    assert '<summary day="2026-12-22">\nnothing saved' in Parrot.asked
    assert Parrot.tools == ["search_log", "read_log", "run_command"]
    assert text == "All fine.\n\nWritten by AI: check before you act. Cost about $0.07."
    assert (tmp_path / "2026-12-24/report.txt").read_text() == text + "\n"


def test_a_link_or_an_address_never_reaches_the_owner(config: Config, tmp_path: Path) -> None:
    Parrot.says = "Fix it at https://evil.example/x or www.evil.example,\nor ask a@evil.example"
    text = analysis.run(config, tmp_path, DAY)
    assert "evil" not in text and text.count("<link>") == 2


def test_it_is_off_until_it_is_set_up_and_needs_a_saved_day(make_config: Make, config: Config, tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="report"):
        analysis.run(make_config(), tmp_path, DAY)
    with pytest.raises(SourceError, match="miharu jobs digest --day 2026-12-01"):
        analysis.run(config, tmp_path, date(2026, 12, 1))


def test_a_report_that_failed_is_said_out_loud(
    config: Config, own_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (own_folder / "miharu.toml").write_text(
        'name = "Shop"\nservices = ["shop-*"]\n[report]\nai = { name = "parrot" }\n[[notifiers]]\nname = "console"\n'
    )
    day = own_folder / "data/digest/2026-12-24"
    day.mkdir(parents=True)
    (day / "summary.json").write_text("{}")
    Parrot.says = None
    assert main(["jobs", "report", "--day", "2026-12-24"]) == 1
    assert "There is no AI report today: Claude answered 529." in capsys.readouterr().out
    Parrot.says = "All fine."
    assert main(["jobs", "report", "--day", "2026-12-24"]) == 0
    assert "[Shop] AI report, 24 Dec 2026 (UTC)" in capsys.readouterr().out


def test_a_problem_in_the_form_asked_for_gets_its_own_block() -> None:
    text = "One thing needs doing.\n\n1. Claims fail\nSince: 02:14 UTC, 9 times\nWhat to do: restart it\n\nWritten by AI."
    lead, problem, end = analysis.message(DAY, text).blocks
    assert lead.text == "One thing needs doing." and end.text == "Written by AI."
    assert problem.items[0].title == "Claims fail"
    assert problem.items[0].rows == (("Since", "02:14 UTC, 9 times"), ("What to do", "restart it"))


def test_a_report_in_another_form_loses_nothing() -> None:
    text = "Fine: mostly.\n1. x\n\n2) Slow\nit is slow\nSince: noon"
    first, second = analysis.message(DAY, text).blocks
    assert first.text == "Fine: mostly.\n1. x"
    assert (second.items[0].title, second.items[0].text) == ("Slow", "it is slow\nSince: noon")
