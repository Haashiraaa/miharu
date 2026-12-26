from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from miharu import alarm, daily_tests
from miharu.schemas import Config
from miharu.text import Cleaner

NOW = datetime(2026, 12, 25, 5, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
Make = Callable[..., Config]


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def _run(config: Config, at: datetime = NOW) -> dict[str, str | None]:
    assert config.tests is not None
    return daily_tests.run(config.tests, Cleaner(), lambda: at)


def _config(make_config: Make, code: str, **more: object) -> Config:
    return make_config(checks=[], tests={"commands": {"order": _python(code)}, **more})


def test_a_failed_test_is_told_by_the_alarm_and_called_over(
    make_config: Make, tmp_path: Path, outbox: type
) -> None:
    broken = _config(make_config, "print('[PASS] a'); print('[FAIL] b for x@y.com'); print('end'); exit(1)")
    assert _run(broken) == {"order": "failed (exit code 1)"}
    for n in range(4):
        alarm.run(broken, tmp_path / "alarm.json", NOW + n * MINUTE)
    messages: list[tuple[str, str]] = outbox.messages  # type: ignore[attr-defined]
    assert len(messages) == 1
    assert "'order' failed (exit code 1). It says: [FAIL] b for <email> (for" in messages[0][1]
    fixed = _config(make_config, "print('[PASS] b')")
    assert _run(fixed) == {"order": None}
    alarm.run(fixed, tmp_path / "alarm.json", NOW + 5 * MINUTE)
    assert messages[1][0] == "[Shop] Working again"


def test_everything_it_printed_is_saved_and_cleaned(make_config: Make) -> None:
    _run(_config(make_config, "import sys; print('to a@b.com'); print('two', file=sys.stderr)"))
    saved = (daily_tests.folder() / "order.txt").read_text()
    assert "to <email>" in saved and "two" in saved


def test_without_a_marked_line_the_last_ones_are_told() -> None:
    assert daily_tests.telling(["a", "b", "", "0 failed", "d"]) == "b | 0 failed | d"
    assert daily_tests.telling(["[FAIL] x", "y", "[FAIL] x"]) == "[FAIL] x"


def test_one_that_cannot_start_or_never_ends_has_failed(
    make_config: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_config(tests={"commands": {"gone": ["/no/such/program"], "ok": _python("")}})
    assert _run(config) == {"gone": "could not be started (No such file or directory)", "ok": None}
    wrong, output = daily_tests.attempt(_python("print('hi', flush=True); import time; time.sleep(60)"), 0)
    assert wrong == "took longer than 0 minutes" and output in ("", "hi\n")


def test_one_that_stopped_running_is_a_problem(make_config: Make) -> None:
    config, state = _config(make_config, ""), {}
    assert alarm.look(config, state, NOW) == {}  # just added: its first run is still to come
    late = alarm.look(config, state, NOW + timedelta(hours=27))
    assert "has not run yet" in "".join(late.values())
    _run(config, NOW + timedelta(hours=28))
    assert alarm.look(config, state, NOW + timedelta(hours=53)) == {}
    late = alarm.look(config, state, NOW + timedelta(hours=55))
    assert "has not run since 2026-12-26 09:00 UTC" in "".join(late.values())


def test_a_test_taken_out_of_the_settings_is_forgotten(make_config: Make) -> None:
    _run(_config(make_config, "exit(1)"))
    assert alarm.look(make_config(checks=[], tests={"commands": {"new": ["x"]}}), {}, NOW) == {}
