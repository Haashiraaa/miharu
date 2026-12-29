from __future__ import annotations

import json
import stat
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from miharu.exceptions.errors import SourceError
from miharu.schemas import LogLine
from miharu.sources.journald import Journald, parse_entry

AT = datetime(2026, 12, 24, 9, tzinfo=UTC)
DAY = date(2026, 12, 24)


def _entry(**fields: object) -> str:
    return json.dumps({"__REALTIME_TIMESTAMP": str(int(AT.timestamp() * 1_000_000)), **fields})


def test_a_service_line() -> None:
    found = parse_entry(_entry(_SYSTEMD_UNIT="shop-api.service", MESSAGE="hi"))
    assert found == LogLine(AT, "shop-api", "hi")


def test_systemd_talking_about_a_service() -> None:
    raw = _entry(_SYSTEMD_UNIT="init.scope", UNIT="shop-bot.service", MESSAGE="Started x")
    assert (found := parse_entry(raw)) and found.service == "shop-bot"


def test_bytes() -> None:
    raw = _entry(_SYSTEMD_UNIT="shop-api.service", MESSAGE=[104, 105, 255])
    assert (found := parse_entry(raw)) and found.message == "hi\ufffd"


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        _entry(MESSAGE="no unit"),
        _entry(_SYSTEMD_UNIT="miharu-alarm.service", MESSAGE="x"),
        _entry(_SYSTEMD_UNIT="shop-api.service", MESSAGE=None),
    ],
)
def test_the_rest_is_skipped(raw: str) -> None:
    assert parse_entry(raw) is None


def _fake_journalctl(folder: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    program = folder / "journalctl"
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")


def test_reading_a_day(own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entry = _entry(_SYSTEMD_UNIT="shop-api.service", MESSAGE="hi")
    _fake_journalctl(own_folder, monkeypatch, f"echo \"$@\" > asked\necho '{entry}'")
    assert [line.message for line in Journald().read(DAY, ["shop-*.service"])] == ["hi"]
    asked = Path("asked").read_text()
    assert "--unit=shop-*.service" in asked
    assert "--since 2026-12-24 00:00:00 UTC --until 2026-12-25 00:00:00 UTC" in asked


def test_a_failure_is_not_an_empty_day(own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_journalctl(own_folder, monkeypatch, "exit 3")
    with pytest.raises(SourceError, match="exit code 3"):
        list(Journald().read(DAY, ["shop-*.service"]))
    monkeypatch.setenv("PATH", "/nowhere")
    with pytest.raises(SourceError, match="could not be started"):
        list(Journald().read(DAY, ["shop-*.service"]))


def test_reading_on_from_a_moment(own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entry = _entry(_SYSTEMD_UNIT="shop-api.service", MESSAGE="hi")
    _fake_journalctl(own_folder, monkeypatch, f"echo \"$@\" > asked\necho '{entry}'")
    before = AT.replace(hour=8, microsecond=5)
    assert [line.message for line in Journald().since(before, AT, ["shop-*.service"])] == ["hi"]
    assert f"--since @{int(before.timestamp())}" in Path("asked").read_text()
    assert list(Journald().since(AT, AT, ["shop-*.service"])) == []  # seen the last time
