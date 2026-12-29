from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from miharu import digest as d
from miharu.exceptions.errors import SourceError
from miharu.schemas import Config, LogLine
from miharu.sections.base import Section

DAY = date(2026, 12, 24)
Make = Callable[..., Config]


class Broken(Section):
    name = "broken"

    def data(self, day: date) -> Any:  # noqa: ANN401
        raise OSError("no database")

    def render(self, today: Any, before: list[Any]) -> list[str]:  # noqa: ANN401
        return ["never"]


def _line(message: str, service: str = "shop-worker") -> LogLine:
    return LogLine(datetime(2026, 12, 24, 9, tzinfo=UTC), service, message)


def test_the_saved_day_is_clean_and_leaves_out_what_is_skipped(make_config: Make, tmp_path: Path) -> None:
    config = make_config(sections=[{"name": "requests"}], digest={"skip": [r'HTTP/[\d.]+" [23]\d\d']})
    ok = 'INFO:     203.0.113.7:1 - "GET /me HTTP/1.1" 200 OK'
    bad = 'INFO:     203.0.113.7:1 - "GET /me HTTP/1.1" 500 Internal Server Error'
    message = d.write_day(config, tmp_path, DAY, [_line(ok), _line(bad), _line("[ERROR] for a@b.com")]).body
    folder = tmp_path / "2026-12-24"
    everything = "".join(p.read_text() for p in folder.iterdir())
    assert sorted(p.name for p in folder.iterdir()) == ["log.txt", "summary.json", "summary.txt"]
    assert "203.0" not in everything and "a@b.com" not in everything
    assert "200 OK" not in everything and "500 Internal" in everything
    assert "Web requests: 2, failed (5xx): 1" in message


def test_days_are_compared_and_new_problems_come_first(make_config: Make, tmp_path: Path) -> None:
    config, old = make_config(), "[ERROR] claim failed"
    d.write_day(config, tmp_path, DAY - timedelta(days=2), [_line(old)] * 4)
    d.write_day(config, tmp_path, DAY - timedelta(days=1), [_line("[INFO] fine")])
    message = d.write_day(config, tmp_path, DAY, [_line(old)] * 9 + [_line("[WARNING] slow order=8")]).body
    assert "Errors: 9 (the day before 0, two days before 4)" in message
    assert [row for row in message.splitlines() if row.startswith("- ")] == [
        "- NEW warning x1 shop-worker: slow order=N",
        "- error x9 shop-worker: claim failed",
    ]


def test_nothing_is_called_new_on_the_first_day(make_config: Make, tmp_path: Path) -> None:
    message = d.write_day(make_config(), tmp_path, DAY, [_line("[ERROR] claim failed")]).body
    assert "NEW" not in message and "the day before" not in message


def test_starts_and_crashes(make_config: Make, tmp_path: Path) -> None:
    lines = [
        _line("Started shop-worker.service - Shop worker."),
        _line("shop-worker.service: Main process exited, code=exited, status=1/FAILURE"),
        _line("[INFO] Started counting"),
    ]
    message = d.write_day(make_config(), tmp_path, DAY, lines).body
    assert "Service starts: shop-worker 1" in message
    assert "Crash messages: shop-worker 1" in message


def test_a_section_that_breaks_does_not_lose_the_day(make_config: Make, tmp_path: Path) -> None:
    config = make_config(sections=[{"name": "broken"}])
    message = d.write_day(config, tmp_path, DAY, [_line("[ERROR] x")]).body
    assert "Errors: 1" in message and "broken: could not be read" in message


def test_an_empty_journal_says_so(make_config: Make, tmp_path: Path) -> None:
    assert "No log lines at all" in d.write_day(make_config(), tmp_path, DAY, []).body


def test_a_read_that_fails_keeps_the_log_saved_before(make_config: Make, tmp_path: Path) -> None:
    def half() -> Iterator[LogLine]:
        yield _line("[INFO] half")
        raise SourceError("gone")

    d.write_day(make_config(), tmp_path, DAY, [_line("[INFO] whole")])
    with pytest.raises(SourceError):
        d.write_day(make_config(), tmp_path, DAY, half())
    assert "whole" in (tmp_path / "2026-12-24" / "log.txt").read_text()


def test_a_flood_of_different_errors_is_bounded(
    make_config: Make, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(d, "MAX_KINDS", 2)
    monkeypatch.setattr(d, "MAX_LOG_CHARS", 100)
    d.write_day(make_config(), tmp_path, DAY, [_line(f"[ERROR] kind {c}") for c in "abcdefghij"])
    folder = tmp_path / "2026-12-24"
    issues = json.loads((folder / "summary.json").read_text())["issues"]
    assert issues["shop-worker: (other)"]["count"] == 8 and len(issues) == 3
    log = (folder / "log.txt").read_text()
    assert log.endswith("(cut: too long)\n") and log.count("(cut") == 1


def test_prune_removes_old_days_and_nothing_else(tmp_path: Path) -> None:
    root = tmp_path / "digest"
    for name in ("2026-12-01", "2026-12-09", "2026-12-10", "2026-12-24", "keep-me"):
        (root / name).mkdir(parents=True)
    d.prune(root, DAY, keep_days=14)
    assert sorted(p.name for p in root.iterdir()) == ["2026-12-10", "2026-12-24", "keep-me"]


class Leaky(Section):
    name = "leaky"

    def data(self, day: date) -> Any:  # noqa: ANN401
        return {"a@b.com": [{"message": "for a@b.com", "count": 2}]}

    def render(self, today: Any, before: list[Any]) -> list[str]:  # noqa: ANN401
        return [str(today)]


def test_what_a_section_saves_is_cleaned_too(make_config: Make, tmp_path: Path) -> None:
    message = d.write_day(make_config(sections=[{"name": "leaky"}]), tmp_path, DAY, [_line("[INFO] x")]).body
    assert "{'<email>': [{'message': 'for <email>', 'count': 2}]}" in message


def test_the_blocks_say_what_the_text_says(make_config: Make, tmp_path: Path) -> None:
    config = make_config(sections=[{"name": "requests"}, {"name": "broken"}])
    d.write_day(config, tmp_path, DAY - timedelta(days=1), [_line("[INFO] fine")])
    message = d.write_day(config, tmp_path, DAY, [_line("[ERROR] claim failed for order=8")] * 2)
    errors, warnings = message.blocks[0].stats
    assert (errors.value, errors.note, errors.tone) == ("2", "0 the day before", "bad")
    assert (warnings.value, warnings.tone) == ("0", "good")
    assert message.blocks[1].rows == (("broken", "could not be read"),)
    item = message.blocks[-1].items[0]
    assert (item.badge, item.title, item.log) == ("NEW", "shop-worker", "claim failed for order=N")
