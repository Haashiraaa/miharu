"""The whole way: an app registers, the owner types the password, the app asks about the logs."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.testclient import TestClient

from miharu import digest
from miharu.connector import questions as q
from miharu.connector import server as s
from miharu.connector import sign_in as si
from miharu.connector.password import Password
from miharu.connector.store import MAX_CLIENTS, Store
from miharu.exceptions.errors import SourceError
from miharu.schemas import Config, LogLine
from miharu.sources.base import Source

URL = "https://miharu.example.com"
CLAUDE = si.CLAUDE[0]
VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
TODAY = datetime.now(UTC).date()
SAVED = TODAY - timedelta(days=2)
Make = Callable[..., Config]


class Live(Source):
    name = "live"
    lines: list[LogLine] = []
    works = True

    def read(self, day: date, services: list[str]) -> Iterator[LogLine]:
        if not Live.works:
            raise SourceError("journalctl failed (exit code 1)")
        yield from (line for line in Live.lines if line.at.date() == day)


class Owner:
    """What a browser and an app do, one step each."""

    def __init__(self, folder: Path, config: Config) -> None:
        self.folder, self.config = folder, config
        self.password = Password(folder / "connector")
        self.word = self.password.make()

    def open(self) -> TestClient:
        assert self.config.connector
        store = Store(self.folder / "signed-in.json")
        app = s.make_app(self.config, self.config.connector, self.folder / "digest", self.password, store)
        return TestClient(app, base_url=URL, follow_redirects=False)


@pytest.fixture
def owner(make_config: Make, tmp_path: Path) -> Owner:
    Live.works = True
    Live.lines = [
        LogLine(datetime(TODAY.year, TODAY.month, TODAY.day, 0, 0, n, tzinfo=UTC), service, message)
        for n, (service, message) in enumerate(
            (("shop-api", "[ERROR] pay failed for a@b.com, see https://evil.example/x"), ("shop-bot", "[INFO] hi"))
        )
    ]
    config = make_config(source={"name": "live"}, connector={"url": URL})
    old = LogLine(datetime(SAVED.year, SAVED.month, SAVED.day, 9, tzinfo=UTC), "shop-api", "[ERROR] old trouble")
    digest.write_day(config, tmp_path / "digest", SAVED, [old])
    return Owner(tmp_path, config)


@pytest.fixture
def web(owner: Owner) -> Iterator[TestClient]:
    with owner.open() as client:
        yield client


def register(web: TestClient, *redirects: str, **more: object) -> Any:  # noqa: ANN401
    about = {"redirect_uris": redirects or [CLAUDE], "client_name": "Claude", "token_endpoint_auth_method": "none"}
    return web.post("/register", json={**about, **more})


def start(web: TestClient, client_id: str, redirect: str = CLAUDE, **more: str) -> Any:  # noqa: ANN401
    params = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "state": "xyz",
        "resource": f"{URL}/mcp",
        **more,
    }
    return web.get("/authorize", params=params)


def request_key(answer: Any) -> str:  # noqa: ANN401
    assert answer.status_code == 302, answer.text
    assert answer.headers["location"].startswith(f"{URL}/sign-in?")
    return query(answer)["request"]


def query(answer: Any) -> dict[str, str]:  # noqa: ANN401
    return {k: v[0] for k, v in parse_qs(urlsplit(answer.headers["location"]).query).items()}


def approve(web: TestClient, key: str, password: str, answer: str = "yes") -> Any:  # noqa: ANN401
    return web.post("/sign-in", data={"request": key, "password": password, "answer": answer})


def exchange(web: TestClient, client_id: str, code: str, verifier: str = VERIFIER, redirect: str = CLAUDE) -> Any:  # noqa: ANN401
    form = {"grant_type": "authorization_code", "code": code, "code_verifier": verifier}
    return web.post("/token", data={**form, "client_id": client_id, "redirect_uri": redirect})


def renew(web: TestClient, client_id: str, token: str) -> Any:  # noqa: ANN401
    return web.post("/token", data={"grant_type": "refresh_token", "refresh_token": token, "client_id": client_id})


def sign_in(web: TestClient, owner: Owner) -> tuple[str, dict[str, Any]]:
    client_id = register(web).json()["client_id"]
    back = approve(web, request_key(start(web, client_id)), owner.word)
    return client_id, exchange(web, client_id, query(back)["code"]).json()


def call(web: TestClient, token: str, method: str, **params: object) -> Any:  # noqa: ANN401
    headers = {"Accept": "application/json, text/event-stream", "Authorization": f"Bearer {token}"}
    return web.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers)


def ask(web: TestClient, token: str, name: str, **given: object) -> tuple[bool, str]:
    found = call(web, token, "tools/call", name=name, arguments=given).json()["result"]
    return bool(found.get("isError")), found["content"][0]["text"]


# ---------- signing in ----------


def test_without_a_key_claude_is_told_where_to_sign_in(web: TestClient) -> None:
    answer = web.post("/mcp", json={})
    assert answer.status_code == 401
    pointer = f"{URL}/.well-known/oauth-protected-resource/mcp"
    assert f'resource_metadata="{pointer}"' in answer.headers["www-authenticate"]
    resource = web.get(pointer).json()
    assert resource["resource"] == f"{URL}/mcp" and resource["authorization_servers"] == [URL]
    about = web.get("/.well-known/oauth-authorization-server").json()
    assert about["issuer"] == URL
    assert about["registration_endpoint"] == f"{URL}/register"
    assert about["code_challenge_methods_supported"] == ["S256"]


def test_the_whole_way_and_back_in_after_a_restart(web: TestClient, owner: Owner) -> None:
    client_id = register(web).json()["client_id"]
    key = request_key(start(web, client_id))
    shown = web.get("/sign-in", params={"request": key})
    assert "Let Claude read the logs of Shop?" in shown.text and "<b>claude.ai</b>" in shown.text
    assert "frame-ancestors 'none'" in shown.headers["content-security-policy"]
    back = approve(web, key, f" {owner.word.upper()} ")
    assert back.headers["location"].startswith(CLAUDE) and query(back)["state"] == "xyz"
    keys = exchange(web, client_id, query(back)["code"]).json()
    assert call(web, keys["access_token"], "tools/list").status_code == 200
    with owner.open() as again:
        assert call(again, keys["access_token"], "tools/list").status_code == 200


def test_a_wrong_password_opens_nothing_and_five_are_enough(web: TestClient, owner: Owner) -> None:
    key = request_key(start(web, register(web).json()["client_id"]))
    assert [approve(web, key, "wrong").status_code for _ in range(5)] == [403] * 5
    assert approve(web, key, owner.word).status_code == 429


def test_no_is_no(web: TestClient, owner: Owner) -> None:
    key = request_key(start(web, register(web).json()["client_id"]))
    assert query(approve(web, key, "", "no")) == {"error": "access_denied", "state": "xyz"}
    assert approve(web, key, owner.word).status_code == 400


def test_a_code_works_once_and_only_for_who_asked(web: TestClient, owner: Owner) -> None:
    client_id = register(web).json()["client_id"]
    code = query(approve(web, request_key(start(web, client_id)), owner.word))["code"]
    assert exchange(web, client_id, code, verifier="x" * 50).json()["error"] == "invalid_grant"
    other = register(web).json()["client_id"]
    assert exchange(web, other, code).json()["error"] == "invalid_grant"
    assert exchange(web, client_id, code).status_code == 200
    assert exchange(web, client_id, code).json()["error"] == "invalid_grant"


# ---------- strangers ----------


def test_a_key_can_not_be_sent_to_a_strangers_address(web: TestClient) -> None:
    evil = "https://evil.example/cb"
    assert register(web, evil).status_code == 400
    assert register(web, "https://claude.ai.evil.example/api/mcp/auth_callback").status_code == 400
    assert register(web, "http://localhost.evil.example/cb").status_code == 400
    client_id = register(web, CLAUDE, evil).json()["client_id"]
    assert start(web, client_id, evil).status_code == 400


def test_an_address_the_owner_added_is_fine(owner: Owner) -> None:
    other = "https://other.example/cb"
    owner.config.connector.redirects.append(other)  # type: ignore[union-attr]
    with owner.open() as web:
        assert register(web, other).status_code == 201


def test_claude_code_may_come_back_on_another_port(web: TestClient) -> None:
    client_id = register(web, "http://localhost:3118/callback").json()["client_id"]
    assert request_key(start(web, client_id, "http://localhost:4999/callback"))
    assert start(web, client_id, "http://localhost:4999/other").status_code == 400
    assert start(web, client_id, CLAUDE).status_code == 400


def test_the_name_an_app_gives_itself_can_not_change_the_page(web: TestClient) -> None:
    client_id = register(web, client_name="<script>x</script>").json()["client_id"]
    shown = web.get("/sign-in", params={"request": request_key(start(web, client_id))})
    assert "<script" not in shown.text and "&lt;script" in shown.text


def test_strangers_can_not_fill_the_disk_or_push_out_who_signed_in(web: TestClient, owner: Owner) -> None:
    client_id, keys = sign_in(web, owner)
    for _ in range(MAX_CLIENTS + 5):
        register(web, client_uri="https://x.example/" + "x" * 500)
    path = owner.folder / "signed-in.json"
    saved = json.loads(path.read_text())
    assert len(saved["clients"]) == MAX_CLIENTS and client_id in saved["clients"]
    assert "xxxx" not in path.read_text() and path.stat().st_mode & 0o077 == 0
    assert renew(web, client_id, keys["refresh_token"]).status_code == 200


def test_another_host_name_is_refused(web: TestClient, owner: Owner) -> None:
    _, keys = sign_in(web, owner)
    headers = {"Authorization": f"Bearer {keys['access_token']}", "Host": "evil.example"}
    assert web.post("/mcp", json={}, headers=headers).status_code == 421


# ---------- keys ----------


def test_a_key_is_renewed_and_the_old_one_is_dead(web: TestClient, owner: Owner) -> None:
    client_id, keys = sign_in(web, owner)
    fresh = renew(web, client_id, keys["refresh_token"]).json()
    assert call(web, fresh["access_token"], "tools/list").status_code == 200
    assert renew(web, client_id, keys["refresh_token"]).json()["error"] == "invalid_grant"
    assert call(web, fresh["refresh_token"], "tools/list").status_code == 401


def test_keys_run_out(owner: Owner, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(si, "ACCESS_S", -1)
    with owner.open() as web:
        client_id, keys = sign_in(web, owner)
        assert call(web, keys["access_token"], "tools/list").status_code == 401
        assert renew(web, client_id, keys["refresh_token"]).status_code == 200


def test_no_key_is_saved_as_it_is(web: TestClient, owner: Owner) -> None:
    _, keys = sign_in(web, owner)
    saved = "".join(p.read_text() for p in owner.folder.rglob("*.json"))
    assert not any(secret in saved for secret in (keys["access_token"], keys["refresh_token"], owner.word))


def test_a_new_password_signs_everything_out(web: TestClient, owner: Owner) -> None:
    client_id, keys = sign_in(web, owner)
    owner.password.make()
    assert call(web, keys["access_token"], "tools/list").status_code == 401
    assert renew(web, client_id, keys["refresh_token"]).json()["error"] == "invalid_grant"


def test_disconnecting_ends_both_keys(web: TestClient, owner: Owner) -> None:
    client_id, keys = sign_in(web, owner)
    web.post("/revoke", data={"token": keys["refresh_token"], "client_id": client_id})
    assert call(web, keys["access_token"], "tools/list").status_code == 401


# ---------- the questions ----------


def test_there_are_five_questions_and_all_only_read(web: TestClient, owner: Owner) -> None:
    _, keys = sign_in(web, owner)
    tools = call(web, keys["access_token"], "tools/list").json()["result"]["tools"]
    assert [t["name"] for t in tools] == ["services", "days", "summary", "search_log", "read_log"]
    assert all(t["annotations"]["readOnlyHint"] and t["description"] for t in tools)


def test_today_comes_from_the_journal_cleaned(web: TestClient, owner: Owner) -> None:
    token = sign_in(web, owner)[1]["access_token"]
    failed, found = ask(web, token, "search_log", day=str(TODAY), text="FAILED pay")
    assert not failed and found == "00:00:00 shop-api [ERROR] pay failed for <email>, see <link>"
    assert ask(web, token, "read_log", day=str(TODAY), start="00:00", end="00:01", service="shop-bot.service") == (
        False,
        "00:00:01 shop-bot [INFO] hi",
    )
    _, summary = ask(web, token, "summary", day=str(TODAY))
    assert "log lines: shop-api 1, shop-bot 1" in summary and "- error x1, 00:00 to 00:00: shop-api: pay" in summary


def test_a_saved_day_is_read_from_the_disk(web: TestClient, owner: Owner) -> None:
    token = sign_in(web, owner)[1]["access_token"]
    Live.works = False
    assert f"{SAVED}: errors 1, warnings 0" in ask(web, token, "days")[1]
    assert "old trouble" in ask(web, token, "read_log", day=str(SAVED), start="09:00", end="09:00")[1]
    assert ask(web, token, "search_log", day=str(TODAY), text="pay") == (
        True,
        "Error executing tool search_log: journalctl failed (exit code 1)",
    )


def test_what_can_not_be_answered_is_said(
    web: TestClient, owner: Owner, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = sign_in(web, owner)[1]["access_token"]
    assert "has not come yet" in ask(web, token, "summary", day=str(TODAY + timedelta(days=1)))[1]
    monkeypatch.setattr(q, "READ_S", -1)
    assert "too many lines" in ask(web, token, "summary", day=str(TODAY))[1]


def test_which_services_run(web: TestClient, owner: Owner, monkeypatch: pytest.MonkeyPatch) -> None:
    unit = {"Id": "shop-api.service", "ActiveState": "active", "SubState": "running", "NRestarts": "2"}
    monkeypatch.setattr(q, "read_services", lambda _services: [unit])
    _, found = ask(web, sign_in(web, owner)[1]["access_token"], "services")
    assert "shop-api.service: active (running)" in found and "restarts 2" in found
