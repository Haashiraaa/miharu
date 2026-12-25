from __future__ import annotations

from pathlib import Path

import pytest

from miharu.checks.base import Check
from miharu.config import load_config
from miharu.exceptions.errors import ConfigError
from miharu.scripts.setup.config import EXAMPLE

BASE = 'name = "Shop"\nservices = ["shop-*"]\n'
TELEGRAM = '[[notifiers]]\nname = "telegram"\nsettings = { bot_token = "env:BOT", chat_id = "4" }\n'


def _write(folder: Path, text: str) -> None:
    (folder / "miharu.toml").write_text(text)


def test_the_example_is_valid(own_folder: Path) -> None:
    _write(own_folder, EXAMPLE.read_text())
    config = load_config()
    assert config.services == ["myapp-*.service"]
    assert [c.name for c in config.checks] == ["systemd"]


def test_secrets_come_from_env_file_and_the_environment_wins(
    own_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(own_folder, BASE + TELEGRAM)
    (own_folder / ".env").write_text("BOT=from-file\n")
    assert load_config().notifiers[0].settings["bot_token"] == "from-file"
    monkeypatch.setenv("BOT", "from-environment")
    assert load_config().notifiers[0].settings["bot_token"] == "from-environment"


def test_a_missing_secret_is_named(own_folder: Path) -> None:
    _write(own_folder, BASE + TELEGRAM)
    with pytest.raises(ConfigError, match="BOT is not set"):
        load_config()


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("name = ", "not valid TOML"),
        ('name = "x"', "services"),
        (BASE + "servces = 1", "servces"),
        ('name = "x"\nservices = ["--all"]', "service name"),
        (BASE + '[[clean]]\npattern = "("\nreplace = ""', "regular expression"),
        ('plugins = ["no_such_module"]\n' + BASE, "no_such_module"),
    ],
)
def test_mistakes_are_explained(own_folder: Path, text: str, says: str) -> None:
    _write(own_folder, text)
    with pytest.raises(ConfigError, match=says):
        load_config()


def test_no_file_says_how_to_make_one() -> None:
    with pytest.raises(ConfigError, match="miharu setup config"):
        load_config()


def test_a_plugin_beside_the_settings_file_is_found(own_folder: Path) -> None:
    (own_folder / "shop_checks_for_test.py").write_text(
        "from miharu.checks.base import Check\n"
        "class Queue(Check):\n"
        "    name = 'shop-queue'\n"
        "    def run(self, services, state, now):\n"
        "        return {}\n"
    )
    _write(own_folder, 'plugins = ["shop_checks_for_test"]\n' + BASE)
    load_config()
    assert "shop-queue" in Check.names()
