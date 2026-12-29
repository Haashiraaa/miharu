from __future__ import annotations

from collections.abc import Callable

import pytest

from miharu.schemas import Config, Message
from miharu.send import arrived, describe, tell
from tests.conftest import Outbox

BOTH = [{"name": "outbox"}, {"name": "console"}]


def test_one_channel_failing_does_not_stop_the_next(
    make_config: Callable[..., Config], outbox: type[Outbox], capsys: pytest.CaptureFixture[str]
) -> None:
    outbox.works = False
    results = tell(make_config(notifiers=BOTH), Message("Down", "body"), first_only=True)
    assert results == [("outbox", "failed: RuntimeError"), ("console", "sent")]
    assert arrived(results) and "[Shop] Down" in capsys.readouterr().out


def test_first_only_stops_after_one(make_config: Callable[..., Config], outbox: type[Outbox]) -> None:
    assert tell(make_config(notifiers=BOTH), Message("s", "b"), first_only=True) == [("outbox", "sent")]
    assert outbox.messages == [("[Shop] s", "b")]


def test_no_channel(make_config: Callable[..., Config]) -> None:
    results = tell(make_config(notifiers=[]), Message("s", "b"))
    assert not arrived(results) and describe(results) == "no notifier is set up"
