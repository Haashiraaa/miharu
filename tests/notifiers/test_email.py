from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any, Self

import pytest

from miharu.exceptions.errors import SendFailed
from miharu.notifiers import email as e
from miharu.schemas import Block, Item, Message, Stat

SETTINGS = {"host": "smtp.example.com", "user": "me@example.com", "password": "hunter2", "to": "you@example.com"}


class FakeSmtp:
    calls: list[str] = []
    sent: list[EmailMessage] = []
    refuse = False

    def __init__(self, host: str, port: int, **_kwargs: Any) -> None:  # noqa: ANN401
        self.calls.append(f"{type(self).__name__} {host}:{port}")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None: ...

    def starttls(self, **_kwargs: object) -> None:
        self.calls.append("starttls")

    def login(self, _user: str, password: str) -> None:
        if self.refuse:
            raise smtplib.SMTPAuthenticationError(535, password.encode())

    def send_message(self, message: EmailMessage) -> None:
        self.sent.append(message)


class FakeSsl(FakeSmtp): ...


@pytest.fixture(autouse=True)
def smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSmtp.calls, FakeSmtp.sent, FakeSmtp.refuse = [], [], False
    monkeypatch.setattr(e.smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(e.smtplib, "SMTP_SSL", FakeSsl)


def test_port_465_is_encrypted_from_the_start() -> None:
    e.Email(SETTINGS).send("Down\nBcc: x@example.com", "body")
    assert FakeSmtp.calls == ["FakeSsl smtp.example.com:465"]
    message = FakeSmtp.sent[0]
    assert message["From"] == "me@example.com" and message["Bcc"] is None


def test_any_other_port_switches_to_encryption_first() -> None:
    e.Email({**SETTINGS, "port": 587}).send("s", "b")
    assert FakeSmtp.calls == ["FakeSmtp smtp.example.com:587", "starttls"]


def test_a_failure_never_shows_the_password() -> None:
    FakeSmtp.refuse = True
    with pytest.raises(SendFailed, match="SMTPAuthenticationError") as caught:
        e.Email(SETTINGS).send("s", "b")
    assert "hunter2" not in str(caught.value)


def _html(message: Message) -> str:
    e.Email(SETTINGS).deliver(message)
    found = FakeSmtp.sent[-1].get_body(("html",))
    assert found is not None
    return found.get_content()


def test_the_logo_is_inside_and_nothing_is_loaded_from_outside() -> None:
    html = _html(Message("[Shop] Test", "Hello", app="Shop"))
    raw = bytes(FakeSmtp.sent[0])
    assert "cid:miharu-logo" in html and b"Content-ID: <miharu-logo>" in raw and b"image/png" in raw
    assert "http" not in html and "Hello" in html
    plain = FakeSmtp.sent[0].get_body(("plain",))
    assert plain is not None and plain.get_content() == "Hello\n"


def test_a_log_line_cannot_put_html_in_the_email() -> None:
    evil = '<img src="https://evil.example/x">'
    item = Item(evil, evil, rows=((evil, evil),), log=evil, badge=evil)
    blocks = (Block(evil, evil, stats=(Stat(evil, evil, evil),), rows=((evil, evil),), items=(item,)),)
    html = _html(Message(evil, evil, kind=evil, title=evil, blocks=blocks, app=evil))
    assert "<img src=\"https" not in html and html.count("<img") == 1
