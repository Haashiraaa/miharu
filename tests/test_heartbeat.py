from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from miharu import heartbeat
from miharu.scripts.cli import main

URL = "https://hc.example/abc-secret"
CONFIG = """name = "Shop"
services = ["shop-*"]
checks = []
[[notifiers]]
name = "outbox"
"""


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch, own_folder: Path) -> list[str]:
    """The addresses that were opened, with the heartbeat set in .env."""
    found: list[str] = []

    def get(url: str, timeout: float) -> object:
        found.append(url)
        return SimpleNamespace(status_code=200, text="OK")

    monkeypatch.setattr(heartbeat.requests, "get", get)
    (own_folder / ".env").write_text(f"MIHARU_HEARTBEAT_URL={URL}\n")
    (own_folder / "miharu.toml").write_text(CONFIG)
    return found


def test_it_beats_after_a_run_of_the_alarm(opened: list[str]) -> None:
    assert main(["jobs", "alarm"]) == 0
    assert opened == [URL]


def test_without_an_address_nothing_is_opened(opened: list[str], own_folder: Path) -> None:
    (own_folder / ".env").write_text("")
    assert main(["jobs", "alarm"]) == 0
    assert opened == [] and heartbeat.beat() is None


def test_silent_when_an_alarm_could_not_be_sent(
    opened: list[str], own_folder: Path, outbox: type
) -> None:
    """Then the outside service is the only one left that can say something."""
    settings = CONFIG.replace("checks = []", 'checks = [{ name = "http", settings = { url = "http://x" } }]')
    (own_folder / "miharu.toml").write_text(settings + "[alarm]\nconfirm = 1\n")
    outbox.works = False  # type: ignore[attr-defined]
    assert main(["jobs", "alarm"]) == 1 and opened == []
    outbox.works = True  # type: ignore[attr-defined]
    assert main(["jobs", "alarm"]) == 0 and opened == [URL]


def test_check_channels_tries_it_too(
    opened: list[str], outbox: type, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", "channels"]) == 0
    assert "heartbeat: sent" in capsys.readouterr().out and opened == [URL]


@pytest.mark.parametrize(
    ("code", "text", "said"),
    [(500, "", "error (500)"), (200, "OK (not found)", "does not know")],
)
def test_a_wrong_address_is_noticed(
    monkeypatch: pytest.MonkeyPatch, code: int, text: str, said: str
) -> None:
    monkeypatch.setattr(
        heartbeat.requests, "get", lambda *_a, **_k: SimpleNamespace(status_code=code, text=text)
    )
    assert said in heartbeat.ping(URL)


def test_no_answer_does_not_stop_the_alarm_or_print_the_address(
    opened: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(url: str, timeout: float) -> object:
        raise requests.ConnectionError(f"no route to {url}")

    monkeypatch.setattr(heartbeat.requests, "get", fail)
    assert main(["jobs", "alarm"]) == 0
    printed = capsys.readouterr()
    assert "abc-secret" not in printed.out + printed.err
