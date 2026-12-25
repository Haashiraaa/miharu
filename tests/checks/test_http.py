from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import requests

from miharu.checks.http import Http
from miharu.schemas import Problems

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)


def _run(monkeypatch: pytest.MonkeyPatch, result: int | Exception) -> Problems:
    def request(session: requests.Session, *_args: object, **_kwargs: object) -> SimpleNamespace:
        assert session.trust_env is False
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(status_code=result)

    monkeypatch.setattr(requests.Session, "request", request)
    return Http({"url": "http://me:hunter2@127.0.0.1:8000/health?key=k"}).run([], {}, NOW)


def test_an_answer_is_fine(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run(monkeypatch, 200) == {}


@pytest.mark.parametrize("result", [503, requests.ConnectionError("me:hunter2@")])
def test_an_error_or_no_answer_is_a_problem_without_the_login(
    monkeypatch: pytest.MonkeyPatch, result: int | Exception
) -> None:
    found = _run(monkeypatch, result)
    assert list(found) == ["127.0.0.1:8000/health"]
    assert "hunter2" not in str(found) and "key=" not in str(found)
