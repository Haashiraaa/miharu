"""miharu/lookup.py: what the AI can read, and above all what it can't."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from miharu.ai.base import use
from miharu.lookup import MAX_ROWS, Days, tools
from miharu.schemas import ReportConfig
from miharu.text import Cleaner

Ask = Callable[..., tuple[str, bool]]
LOG = """\
09:14:33 shop-api [ERROR] pay failed order=8
09:15:02 shop-worker [ERROR] pay failed order=9
11:00:00 shop-api [INFO] fine
"""


@pytest.fixture
def ask(tmp_path: Path) -> Ask:
    day = tmp_path / "digest" / "2026-12-24"
    day.mkdir(parents=True)
    (day / "log.txt").write_text(LOG)
    code = tmp_path / "code"
    code.mkdir()
    (tmp_path / "outside.py").write_text("hunter2 = 1\n")
    files = {"pay.py": "def pay():\n    log('pay failed', to='ada@example.com')\n", ".gitignore": "local.py\n"}
    files |= {"local.py": "hunter2", ".env": "KEY=hunter2", ".env.production": "KEY=hunter2", "certs/site.key": "hunter2"}
    for name, content in files.items():
        (code / name).parent.mkdir(exist_ok=True)
        (code / name).write_text(content)
    (code / "link.py").symlink_to(tmp_path / "outside.py")
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    subprocess.run(["git", "-C", str(code), "add", "-A"], check=True)
    config = ReportConfig.model_validate(
        {
            "ai": {"name": "claude"},
            "code_dir": str(code),
            "commands": {"mail": ["echo", "from ada@example.com; $(id)"], "slow": ["sleep", "5"]},
        }
    )
    found = tools(Days(tmp_path / "digest"), config, Cleaner())
    return lambda tool, /, **given: use(found, tool, given)


def test_searching_and_reading_a_log(ask: Ask) -> None:
    both, _ = ask("search_log", day="2026-12-24", text="FAILED pay")
    assert both.count("\n") == 1
    one, _ = ask("search_log", day="2026-12-24", text="pay", service="shop-worker")
    assert one == "09:15:02 shop-worker [ERROR] pay failed order=9"
    late, _ = ask("read_log", day="2026-12-24", start="09:15", end="11:00")
    assert late.splitlines()[0].startswith("09:15:02") and "fine" in late
    assert ask("read_log", day="2026-12-24", start="01:00", end="02:00")[0] == "nothing was logged then"


def test_a_day_that_is_not_saved_or_not_a_day(ask: Ask) -> None:
    assert ask("search_log", day="2026-12-01", text="pay") == (
        "that did not work: ValueError: no log is saved for 2026-12-01",
        False,
    )
    assert not ask("search_log", day="../../etc", text="pay")[1]


def test_a_long_answer_is_cut(ask: Ask, tmp_path: Path) -> None:
    (tmp_path / "digest/2026-12-24/log.txt").write_text("09:00:00 shop-api x1\n" * 5000)
    found, _ = ask("search_log", day="2026-12-24", text="x1")
    assert found.count("shop-api") == MAX_ROWS and found.endswith("(there is more: ask for less at a time)")


def test_a_command_runs_as_written_and_its_output_is_cleaned(ask: Ask) -> None:
    assert ask("run_command", name="mail") == ("exit code 0\nfrom <email>; $(id)", True)


@pytest.mark.parametrize("given", [{"name": "id"}, {"name": "mail; id"}, {"name": "mail", "args": ["x"]}])
def test_no_other_command_can_run(ask: Ask, given: dict[str, object]) -> None:
    assert not ask("run_command", **given)[1]


def test_a_command_that_hangs_is_stopped(ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miharu.lookup.COMMAND_S", 0.1)
    found, worked = ask("run_command", name="slow")
    assert not worked and "TimeoutExpired" in found


def test_reading_code(ask: Ask) -> None:
    assert ask("search_code", text="pay failed")[0] == "pay.py:2:     log('pay failed', to='<email>')"
    assert ask("read_code", file="pay.py", line=2)[0].startswith("pay.py:2:")


def test_secrets_ignored_files_and_links_out_are_not_code(ask: Ask) -> None:
    assert ask("search_code", text="hunter2")[0] == "no line has all of these words"
    for name in ("local.py", ".env", ".env.production", "certs/site.key", "link.py", "../outside.py", "/etc/passwd"):
        assert not ask("read_code", file=name)[1], name
