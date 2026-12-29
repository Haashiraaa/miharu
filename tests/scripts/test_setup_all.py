"""`miharu setup all`, answered the way a person would. sudo and systemctl are stand-ins."""

from __future__ import annotations

import stat
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from dotenv import dotenv_values

from miharu import heartbeat
from miharu.config import load_config
from miharu.exceptions.errors import SendFailed
from miharu.notifiers.email import Email
from miharu.schemas import Message
from miharu.scripts.cli import main
from miharu.scripts.setup import _answers as answers

UNIT = "Id={name}.service\\nActiveState=active\\nSubState=running\\nUnitFileState=enabled\\nType=simple\\nNRestarts=0\\n"
URL = "https://hc.example/abc"
Answer = Callable[..., None]


@pytest.fixture
def server(own_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    programs, units = own_folder / "bin", own_folder / "units"
    programs.mkdir()
    units.mkdir()
    (units / "shop-api.service").touch()
    (units / "miharu-alarm.service").touch()
    (units / "ssh.service").symlink_to("/dev/null")
    # knows shop-api and nothing else
    systemctl = f'case "$*" in *shop*) printf \'{UNIT.format(name="shop-api")}\';; esac'
    for name, script in (("docker", "exit 1"), ("systemctl", systemctl), ("sudo", f'echo "$@" >> {own_folder}/sudo.log')):
        (programs / name).write_text(f"#!/bin/sh\n{script}\n")
        (programs / name).chmod(stat.S_IRWXU)
    monkeypatch.setenv("PATH", f"{programs}:/usr/bin:/bin")
    monkeypatch.setattr(answers, "UNITS", units)
    monkeypatch.setattr(heartbeat, "ping", lambda url: "sent" if url == URL else "failed: x")
    return own_folder


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Subjects sent. The server takes only one password."""
    sent: list[str] = []

    def deliver(self: Email, message: Message) -> None:
        if self.settings.password.get_secret_value() != "it's \\ right":
            raise SendFailed("the mail server did not take it (SMTPAuthenticationError)")
        sent.append(message.subject)

    monkeypatch.setattr(Email, "deliver", deliver)
    return sent


@pytest.fixture
def answer(monkeypatch: pytest.MonkeyPatch) -> Answer:
    def give(*given: str, passwords: tuple[str, ...] = ("it's \\ right",)) -> None:
        typed: Iterator[str] = iter(given)
        hidden: Iterator[str] = iter(passwords)

        def reply(_question: str) -> str:
            try:
                return next(typed)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", reply)
        monkeypatch.setattr(answers, "getpass", lambda _q: next(hidden))

    return give


def test_from_nothing_to_running(
    server: Path, mail: list[str], answer: Answer, capsys: pytest.CaptureFixture[str]
) -> None:
    # name, services (suggested), from, host, port, to, heartbeat, install
    answer('My "Shop"', "", "me@gmail.com", "", "", "", URL, "")
    assert main(["setup", "all"]) == 0
    config = load_config()
    assert (config.name, config.services) == ('My "Shop"', ["shop-api.service"])
    assert config.notifiers[0].settings == {
        "host": "smtp.gmail.com", "port": 465, "user": "me@gmail.com",
        "password": "it's \\ right", "to": "me@gmail.com",
    }  # fmt: skip
    assert mail == ['[My "Shop"] Test']
    assert dotenv_values(server / ".env")["MIHARU_HEARTBEAT_URL"] == URL
    assert stat.S_IMODE((server / ".env").stat().st_mode) == 0o600
    ran = (server / "sudo.log").read_text().splitlines()
    assert ran[0].startswith("cp ") and ran[0].endswith("miharu-digest.timer /etc/systemd/system/")
    assert ran[1:] == ["systemctl daemon-reload", "systemctl enable --now miharu-alarm.timer miharu-digest.timer"]
    out = capsys.readouterr().out
    assert "Watching shop-api." in out and "Everything is working." in out
    assert "right" not in out and URL not in out


def test_wrong_answers_are_asked_again(server: Path, mail: list[str], answer: Answer) -> None:
    answer(
        "Shop", "nope", "--flag", "shop-*",
        "me@gmail.com", "", "abc", "",
        "", "", "465", "",
        "", "", "", "",
        "https://wrong", URL, "",
        passwords=("x", "wrong", "it's \\ right"),
    )  # fmt: skip
    assert main(["setup", "all"]) == 0
    assert mail == ["[Shop] Test"] and load_config().services == ["shop-*.service"]


def test_stopping_halfway_saves_nothing(server: Path, mail: list[str], answer: Answer) -> None:
    answer("Shop", "")
    assert main(["setup", "all"]) == 1
    assert not (server / "miharu.toml").exists() and not (server / ".env").exists()


def test_running_it_again_keeps_the_settings(
    server: Path, mail: list[str], answer: Answer, capsys: pytest.CaptureFixture[str]
) -> None:
    answer("Shop", "", "me@gmail.com", "", "", "", "", "n")
    assert main(["setup", "all"]) == 1  # not installed
    assert not (server / "sudo.log").exists()
    kept = (server / "miharu.toml").read_text(), (server / ".env").read_text()
    answer("", "y")  # no heartbeat, install
    assert main(["setup", "all"]) == 0
    assert ((server / "miharu.toml").read_text(), (server / ".env").read_text()) == kept
    assert len(mail) == 2 and "email: sent" in capsys.readouterr().out


def test_an_install_that_fails_says_which_command(
    server: Path, mail: list[str], answer: Answer, capsys: pytest.CaptureFixture[str]
) -> None:
    (server / "bin/sudo").write_text("#!/bin/sh\nexit 1\n")
    answer("Shop", "", "me@gmail.com", "", "", "", "", "")
    assert main(["setup", "all"]) == 1
    assert "This did not work: sudo cp" in capsys.readouterr().out


def test_an_env_file_that_is_there_is_only_added_to(own_folder: Path) -> None:
    env = own_folder / ".env"
    env.write_text("# mine\nA=1")
    answers.save_secret(env, "B", "two words")
    assert env.read_text() == "# mine\nA=1\nB='two words'\n"
