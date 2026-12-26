"""Shared test setup. Tests are laid out like the package: miharu/checks/http.py is tested in
tests/checks/test_http.py.

No test reaches the network (one talks to a server it starts itself), systemd or the journal, and each runs in a folder of its own, so a
real miharu.toml, .env or data folder is never read or written.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import requests

from miharu.config.settings import get_settings
from miharu.logger import get_error_log
from miharu.notifiers.base import Notifier
from miharu.schemas import Config


@pytest.fixture(autouse=True)
def own_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.chdir(folder)
    for name in ("MIHARU_CONFIG", "MIHARU_DATA_DIR", "MIHARU_HEARTBEAT_URL", "SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    get_error_log.cache_clear()
    yield folder
    get_settings.cache_clear()
    get_error_log.cache_clear()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(requests.Session, "request", refuse)


class Outbox(Notifier):
    """A channel that remembers what it was given, or fails when told to."""

    name = "outbox"
    messages: list[tuple[str, str]] = []
    works = True

    def send(self, subject: str, body: str) -> None:
        if not Outbox.works:
            raise RuntimeError("down")
        Outbox.messages.append((subject, body))


@pytest.fixture
def outbox() -> type[Outbox]:
    Outbox.messages, Outbox.works = [], True
    return Outbox


@pytest.fixture
def make_config() -> Callable[..., Config]:
    def make(**changes: object) -> Config:
        base = {"name": "Shop", "services": ["shop-*"], "notifiers": [{"name": "outbox"}]}
        return Config.model_validate({**base, **changes})

    return make
