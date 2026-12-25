from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from haashi.utility import JsonlErrorLogger

from miharu.sections.errors import Errors

DAY = date(2026, 12, 24)


def _entry(at: str, context: str = "billing", **changes: object) -> str:
    base = {"timestamp": at, "type": "ValueError", "message": "bad", "context": context, "traceback": "a\nb"}
    return json.dumps({**base, **changes}) + "\n"


def test_what_haashi_writes_is_read(tmp_path: Path) -> None:
    """Written by the real JsonlErrorLogger, so a change of its format breaks this."""
    log = tmp_path / "errors_log.jsonl"
    started = datetime.now(UTC)
    try:
        raise KeyError("order")
    except KeyError as exc:
        JsonlErrorLogger().log_error(exc, context="order 8", path=log)
    if datetime.now(UTC).date() != started.date():
        pytest.skip("midnight passed during the test")
    found = Errors({"files": [log]}).data(started.date())
    assert list(found) == ["KeyError in order N"]
    assert found["KeyError in order N"]["traceback"][-1] == "KeyError: 'order'"


def test_only_the_day_counts_with_its_rotated_files(tmp_path: Path) -> None:
    log = tmp_path / "errors_log.jsonl"
    (tmp_path / "errors_log.jsonl.1").write_text(_entry("2026-12-23T23:59:00+00:00") + _entry("2026-12-24T08:00:00+00:00"))
    log.write_text(
        _entry("2026-12-25T00:30:00+01:00")  # still the 24th in UTC
        + _entry("2026-12-24T09:00:00+00:00", "mail")
        + _entry("not a time")
        + "{half\n"
        + _entry("2026-12-25T00:00:00+00:00")
    )
    section = Errors({"files": [log]})
    with pytest.warns(RuntimeWarning, match="unreadable"):
        found = section.data(DAY)
    assert {name: e["count"] for name, e in found.items()} == {"ValueError in billing": 2, "ValueError in mail": 1}
    assert (found["ValueError in billing"]["first"], found["ValueError in billing"]["last"]) == ("08:00", "23:30")
    with pytest.warns(RuntimeWarning):
        before = section.data(DAY - timedelta(days=1))
    assert section.render(found, [before, None]) == [
        "Errors saved with a traceback: 3 (the day before 1)",
        "- x2 ValueError in billing",
        "- x1 ValueError in mail",
    ]


def test_a_wrong_path_is_not_a_quiet_day(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Errors({"files": [tmp_path / "nope.jsonl"]}).data(DAY)
