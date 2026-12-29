from __future__ import annotations

import stat
from pathlib import Path

import pytest

from miharu.config import load_reading_config
from miharu.connector.password import Password
from miharu.scripts.cli import main

TOML = 'name = "Shop"\nservices = ["shop-*"]\nplugins = ["my_checks"]\n[[notifiers]]\nname = "email"\nsettings = { password = "env:NOT_SET" }'


@pytest.fixture
def toml(own_folder: Path) -> Path:
    path = own_folder / "miharu.toml"
    path.write_text(TOML)
    return path


def test_it_makes_everything_and_says_what_is_left(toml: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["setup", "connector", "--address", "https://Miharu.example.com/mcp"]) == 0
    said = capsys.readouterr().out
    config = load_reading_config()  # without the secret and the plug-in that the alarm needs
    assert config.connector and config.connector.url == "https://miharu.example.com"
    assert toml.read_text().startswith(TOML)
    assert "miharu.example.com {" in said and "https://miharu.example.com/mcp" in said
    word = said.split("password manager:\n\n")[1].split()[0]
    assert Password(Path("data/connector")).matches(word) and word not in Path("data/connector/password.json").read_text()
    unit = Path("data/systemd/miharu-connector.service").read_text()
    assert "DynamicUser=yes" in unit and f"InaccessiblePaths=-{toml.parent}/.env" in unit


def test_again_keeps_the_password_unless_a_new_one_is_asked_for(
    toml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["setup", "connector", "--address", "miharu.example.com"])
    saved = Path("data/connector/password.json").read_text()
    written = toml.read_text()
    capsys.readouterr()
    assert main(["setup", "connector"]) == 0
    assert "password, shown" not in capsys.readouterr().out
    assert Path("data/connector/password.json").read_text() == saved and toml.read_text() == written
    main(["setup", "connector", "--new-password"])
    assert Path("data/connector/password.json").read_text() != saved


@pytest.mark.parametrize("address", ["http://miharu.example.com", "miharu example", "https://a.example/x"])
def test_an_address_that_can_not_work_is_refused(
    toml: Path, address: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["setup", "connector", "--address", address]) == 1
    assert "looks like miharu.example.com" in capsys.readouterr().err
    assert toml.read_text() == TOML


def test_installing(toml: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sudo = tmp_path / "sudo"
    sudo.write_text(f'#!/bin/sh\necho "$@" >> {tmp_path}/log\n')
    sudo.chmod(stat.S_IRWXU)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    assert main(["setup", "connector", "--address", "miharu.example.com", "--install"]) == 0
    assert (tmp_path / "log").read_text().splitlines()[1:] == [
        "systemctl daemon-reload",
        "systemctl enable miharu-connector.service",
        "systemctl stop miharu-connector.service",  # or its user is not made
        'systemd-sysusers --inline u miharu-connector - "miharu connector"',
        "systemctl restart miharu-connector.service",
    ]


def test_the_service_does_not_start_half_set_up(toml: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["jobs", "connector"]) == 1
    assert "the connector is off" in capsys.readouterr().err
    toml.write_text(TOML + '\n[connector]\nurl = "https://miharu.example.com"\n')
    assert main(["jobs", "connector"]) == 1
    assert "no password yet" in capsys.readouterr().err
