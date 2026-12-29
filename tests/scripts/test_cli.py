"""The `miharu` command, run the way a person or a timer runs it."""

from __future__ import annotations

import json
import stat
from collections.abc import Callable
from datetime import UTC, datetime, time
from pathlib import Path

import pytest

from miharu.exceptions.errors import ConfigError
from miharu.schemas import Config
from miharu.scripts.cli import GROUPS, main, scripts_in
from miharu.scripts.setup.timers import units

Make = Callable[..., Config]
UNIT = "Id=myapp-api.service\\nActiveState={state}\\nSubState=x\\nUnitFileState=enabled\\nType=simple\\nNRestarts=0\\n"


@pytest.fixture
def server(own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder set up with the example settings, and stand-ins for systemctl and journalctl."""
    assert main(["setup", "config"]) == 0
    programs = own_folder / "bin"
    programs.mkdir()
    at = int(datetime(2026, 12, 24, 9, tzinfo=UTC).timestamp() * 1_000_000)
    entry = {"__REALTIME_TIMESTAMP": str(at), "_SYSTEMD_UNIT": "myapp-api.service", "MESSAGE": "[ERROR] x"}
    for name, script in (
        ("systemctl", f"printf '{UNIT.format(state='active')}'"),
        ("journalctl", f"echo '{json.dumps(entry)}'"),
    ):
        (programs / name).write_text(f"#!/bin/sh\n{script}\n")
        (programs / name).chmod(stat.S_IRWXU)
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")
    return own_folder


def test_every_group_and_script_is_listed_with_a_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    for group in GROUPS:
        assert main([group]) == 0
        out = capsys.readouterr().out
        for name in scripts_in(group):
            row = next(line for line in out.splitlines() if line.split()[:1] == [name])
            assert len(row.split()) > 3


def test_a_typo_gets_a_hint(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["job"]) == 2 and "'jobs'" in capsys.readouterr().err
    assert main(["jobs", "alram"]) == 2 and "'alarm'" in capsys.readouterr().err


def test_no_settings_file_is_one_sentence(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "now"]) == 1
    err = capsys.readouterr().err
    assert "miharu setup config" in err and "Traceback" not in err


def test_setup_never_replaces_a_settings_file(server: Path) -> None:
    (server / "miharu.toml").write_text("mine")
    assert main(["setup", "config"]) == 1
    assert (server / "miharu.toml").read_text() == "mine"


def test_the_checks_and_channels(server: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "now"]) == 0 and "Everything is working." in capsys.readouterr().out
    assert main(["check", "channels"]) == 0 and "console: sent" in capsys.readouterr().out


def test_the_alarm_speaks_on_the_third_run(server: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (server / "bin/systemctl").write_text(f"#!/bin/sh\nprintf '{UNIT.format(state='failed')}'\n")
    for _ in range(3):
        assert "Something has stopped" not in capsys.readouterr().out
        assert main(["jobs", "alarm"]) == 0
    assert "myapp-api.service is not running" in capsys.readouterr().out


def test_the_summary_is_saved_and_sent(server: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["jobs", "digest", "--day", "2026-12-24"]) == 0
    assert "[My app] Daily summary, 24 Dec 2026 (UTC)" in capsys.readouterr().out


def test_timers_are_written_but_not_installed(server: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["setup", "timers", "--at", "05:30"]) == 0
    written = server / "data/systemd"
    assert len(list(written.iterdir())) == 4
    assert "OnCalendar=*-*-* 05:30:00 UTC" in (written / "miharu-digest.timer").read_text()
    assert f"WorkingDirectory={server}" in (written / "miharu-alarm.service").read_text()
    assert "sudo systemctl enable --now" in capsys.readouterr().out


def test_the_chosen_time_is_kept_when_they_are_written_again(server: Path) -> None:
    timer = server / "data/systemd/miharu-digest.timer"
    assert main(["setup", "timers", "--at", "05:30"]) == main(["setup", "timers"]) == 0
    assert "05:30:00 UTC" in timer.read_text()


def test_the_report_and_the_tests_get_a_timer_only_when_they_are_on(make_config: Make) -> None:
    folder, program = Path("/srv/x"), Path("/usr/bin/miharu")
    assert len(units(folder, program, "me", time(23, 50), make_config())) == 4
    config = make_config(report={"ai": {"name": "claude"}}, explain={}, tests={"commands": {"a": ["x"], "b": ["y"]}})
    found = units(folder, program, "me", time(23, 50), config)
    assert "OnCalendar=*-*-* 00:10:00 UTC" in found["miharu-report.timer"]
    assert "OnCalendar=minutely" in found["miharu-explain.timer"]
    assert "OnCalendar=*-*-* 22:50:00 UTC" in found["miharu-tests.timer"]
    assert "TimeoutStartSec=1860" in found["miharu-tests.service"]  # both, 15 minutes each


def test_a_folder_systemd_would_misread_is_refused(make_config: Make) -> None:
    with pytest.raises(ConfigError, match="special character"):
        units(Path("/srv/my app"), Path("/usr/bin/miharu"), "me", time(6), make_config())
