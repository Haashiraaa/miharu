"""miharu/text.py: what must never reach a saved log, and what must stay readable."""

from __future__ import annotations

import time

import pytest

from miharu.schemas import Replace
from miharu.text import MAX_LINE, Cleaner, level

CLEANER = Cleaner()


@pytest.mark.parametrize(
    ("line", "private"),
    [
        ('INFO:     203.0.113.7:51234 - "GET /api/me HTTP/1.1" 401 Unauthorized', "203.0.113.7"),
        ("peer 2001:db8:41:1234::1 refused", "2001:db8"),
        ("connection to [::1]:5432 failed", "::1"),
        ("mail to ada.obi+x@example.co.uk bounced", "ada.obi"),
        ('GET /reset-password?token=abc123def HTTP/1.1" 404', "abc123def"),
        ("https://api.telegram.org/bot12345678:AAH-abc_DEF/sendMessage", "AAH-abc_DEF"),
        ("postgresql+psycopg://shop:hunter2@localhost/shop", "hunter2"),
        ("api_key='k0SHORT' rejected", "k0SHORT"),
        ("DB_PASSWORD=hunter2", "hunter2"),
        ("JWT_SECRET_KEY=hunter2", "hunter2"),
        ("aws_secret_access_key: hunter2", "hunter2"),
        ('{"password": "two words"}', "two words"),
        ("Authorization: Bearer eyJhbGciOi.abc.def", "eyJhbGciOi"),
        ("bad key k0vglAbCdEf123456789012345678", "k0vglAbCdEf"),
        ("call +2348012345678 now", "2348012345678"),
        ("joined @some_channel", "some_channel"),
        ("joined https://t.me/+AbCdEf", "AbCdEf"),
        ("DETAIL:  Key (email)=(ada@example.com) already exists.", "ada"),
        ("DETAIL:  Key (username)=(ada obi) already exists.", "ada obi"),
        ("[parameters: {'username': 'ada',\n 'dob': '1999-01-01'}]", "1999"),
        ("DETAIL:  Failing row contains (4, ada,\nnull).", "ada"),
    ],
)
def test_private_data_is_removed(line: str, private: str) -> None:
    assert private not in CLEANER.clean(line)


@pytest.mark.parametrize(
    "line",
    [
        "[INFO] order=812 paid total=64250.5 in 1.20s at 12:30:45Z",
        "[WARNING] worker order=9 PaymentRejected: code 2005 balance insufficient",
        '  File "/srv/shop/workers/orders.py", line 341, in run',
        "the model ran out of tokens: 500 used",
        "nginx 1.24.0 started",
    ],
)
def test_what_explains_a_problem_stays(line: str) -> None:
    assert CLEANER.clean(line) == line


def test_a_message_cannot_forge_a_second_line() -> None:
    assert CLEANER.clean("a\n[ERROR] fake\x1b[2J\r\n") == "a | [ERROR] fake [2J"


def test_a_long_message_is_cut_between_words() -> None:
    secret = "k0" + "aB3" * 20
    line = "x" * (MAX_LINE - 10) + " " + secret
    assert CLEANER.clean(line).endswith("x (cut)")
    assert CLEANER.clean("y" * (MAX_LINE + 1)) == "(cut)"


@pytest.mark.parametrize("text", ["a-" * 40_000, "1" * 80_000, "ab.c" * 20_000, "?a=" * 30_000])
def test_a_hostile_line_does_not_stall_it(text: str) -> None:
    started = time.monotonic()
    CLEANER.clean(f"[ERROR] {text[:MAX_LINE - 20]}")
    assert time.monotonic() - started < 2


def test_own_rules() -> None:
    cleaner = Cleaner(
        clean=[Replace(pattern=r"customer=\S+", replace="customer=<name>")],
        alike=[Replace(pattern=r"\border-[a-z]+", replace="ORDER")],
    )
    assert cleaner.clean("[ERROR] customer=ada order-x") == "[ERROR] customer=<name> order-x"
    assert cleaner.pattern("[ERROR] order-x failed") == cleaner.pattern("[ERROR] order-y failed")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("[ERROR] claim failed", "ERROR"),
        ("ERROR:    Exception in ASGI application", "ERROR"),
        ("2026-12-25 06:00:01,123 - shop.pay - WARNING - slow", "WARNING"),
        ("2026-12-25 06:00:01 [WARN] shop: slow", "WARNING"),
        ("[INFO] the ERROR count is 0", "INFO"),
        ('{"level": "error", "msg": "x"}', "ERROR"),
        ("time=1 level=fatal msg=x", "CRITICAL"),
        ("sqlalchemy.exc.OperationalError: (psycopg) gone", "ERROR"),
        ("Traceback (most recent call last): | ValueError: x", "ERROR"),
        ("[LLM] odd", None),
        ("    raise ValueError(x)", None),
    ],
)
def test_level(line: str, expected: str | None) -> None:
    assert level(line) == expected


def test_the_same_problem_on_two_items_is_one_pattern() -> None:
    a = CLEANER.pattern("2026-12-25 06:00:01 [WARNING] shop: close failed order=8: price 65,000.5")
    b = CLEANER.pattern("2026-12-25 09:14:33 [WARNING] shop: close failed order=91: price 140")
    assert a == b == "shop: close failed order=N: price N"
    assert a != CLEANER.pattern("[WARNING] shop: refund failed order=8")
