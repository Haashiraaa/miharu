from __future__ import annotations

from types import SimpleNamespace

import pytest
import requests

from miharu.exceptions.errors import SendFailed
from miharu.notifiers import telegram as t


def _bot() -> t.Telegram:
    return t.Telegram({"bot_token": "1:hunter2", "chat_id": "42"})


def test_a_message_is_posted_and_cut_to_what_telegram_takes(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, str]] = []

    def post(url: str, json: dict[str, str], timeout: float) -> SimpleNamespace:
        assert url == "https://api.telegram.org/bot1:hunter2/sendMessage" and timeout
        sent.append(json)
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(t.requests, "post", post)
    _bot().send("Down", "x" * 9000)
    assert sent[0]["chat_id"] == "42" and sent[0]["text"].startswith("Down\n\nx")
    assert len(sent[0]["text"]) < 4096


def test_a_failure_never_shows_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(url: str, **_kwargs: object) -> None:
        raise requests.ConnectionError(f"no route to {url}")

    monkeypatch.setattr(t.requests, "post", post)
    with pytest.raises(SendFailed) as caught:
        _bot().send("s", "b")
    assert "hunter2" not in str(caught.value) and caught.value.__cause__ is None


def test_a_refusal_is_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    answer = SimpleNamespace(status_code=400, text="chat not found")
    monkeypatch.setattr(t.requests, "post", lambda *_a, **_k: answer)
    with pytest.raises(SendFailed, match="400: chat not found"):
        _bot().send("s", "b")
