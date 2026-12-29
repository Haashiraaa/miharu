"""The Claude plug-in, talking to a stand-in for the Anthropic API on this machine, so that what
the real client sends is what gets checked."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from anthropic import Anthropic

from miharu.ai import claude as c
from miharu.exceptions.errors import AIFailed
from miharu.schemas import RunCommand, Tool

Block = dict[str, Any]


def _text(text: str) -> Block:
    return {"type": "text", "text": text}


def _call(command: str, tool: str = "run_command", number: int = 1) -> Block:
    return {"type": "tool_use", "id": f"toolu_{number}", "name": tool, "input": {"name": command}}


class Api:
    """Answers each request with the next reply; the last one is repeated."""

    def __init__(self) -> None:
        self.replies: list[tuple[int, dict[str, Any]]] = []
        self.asked: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []

    def will(self, stop: str, *content: Block, tokens_in: int = 1000, status: int = 200) -> None:
        usage = {"input_tokens": tokens_in, "output_tokens": 100}
        body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6"}
        body |= {"content": list(content), "stop_reason": stop, "stop_sequence": None, "usage": usage}
        self.replies.append((status, body))

    def answer(self, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
        self.asked.append(body)
        self.headers.append(headers)
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    fake = Api()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            status, reply = fake.answer(body, dict(self.headers))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, format: str, *args: object) -> None: ...

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(c, "connect", lambda key: Anthropic(api_key=key, base_url=url, max_retries=0))
    yield fake
    server.shutdown()
    server.server_close()


def _run(given: dict[str, Any]) -> str:
    if given["name"] != "disk":
        raise ValueError("the commands are: disk")
    return "80% full"


TOOLS = [Tool("run_command", "Run one.", RunCommand, _run)]


def _claude(**settings: object) -> c.Claude:
    return c.Claude({"api_key": "k", **settings})


def test_it_looks_things_up_and_then_answers(api: Api) -> None:
    api.will("tool_use", {"type": "thinking", "thinking": "", "signature": "s"}, _call("disk"))
    api.will("end_turn", _text("The disk fills up."))
    answer = _claude().write("rules", "what is wrong?", TOOLS)
    assert answer.text == "The disk fills up."
    assert answer.usd == pytest.approx(2 * (1000 * 2 + 100 * 10) / 1e6)
    first, second = api.asked
    assert first["system"] == "rules" and first["fallbacks"] == "default"
    assert first["output_config"] == {"effort": "medium"} and first["tool_choice"] == {"type": "auto"}
    assert api.headers[0]["anthropic-beta"] == c.FALLBACK_BETA
    # only ever added to, with the thinking sent back as it came
    assert second["messages"][:1] == first["messages"]
    assert second["messages"][1]["content"][0]["signature"] == "s"
    assert second["messages"][2]["content"][0]["content"] == "80% full"


def test_a_wrong_look_up_is_told_to_the_model(api: Api) -> None:
    api.will("tool_use", _call("rm"), _call("disk", "shell", 2))
    api.will("end_turn", _text("ok"))
    _claude().write("", "q", TOOLS)
    found = api.asked[1]["messages"][2]["content"]
    assert [block["is_error"] for block in found] == [True, True]
    assert "the commands are: disk" in found[0]["content"] and "no tool 'shell'" in found[1]["content"]


@pytest.mark.parametrize("settings", [{"max_turns": 2}, {"max_usd": 0.01}])
def test_out_of_turns_or_money_it_must_write_now(api: Api, settings: dict[str, Any]) -> None:
    api.will("tool_use", _call("disk"))
    api.will("end_turn", _text("ok"))
    assert _claude(**settings).write("", "q", TOOLS).text == "ok"
    assert api.asked[1]["tool_choice"] == {"type": "none"}
    assert api.asked[1]["messages"][-1]["content"][-1]["text"] == c.LAST


def test_it_never_goes_on_for_ever(api: Api) -> None:
    api.will("tool_use", _call("disk"))
    with pytest.raises(AIFailed, match="kept looking"):
        _claude(max_turns=3).write("", "q", TOOLS)
    assert len(api.asked) == 3


def test_a_refusal_or_an_error_is_a_failure(api: Api) -> None:
    api.will("refusal", _text("half a"))
    with pytest.raises(AIFailed, match="refusal"):
        _claude().write("", "q", TOOLS)
    api.replies.clear()
    api.will("end_turn", status=401)
    with pytest.raises(AIFailed, match="401"):
        _claude().write("", "q", TOOLS)


def test_a_long_answer_says_it_was_cut(api: Api) -> None:
    api.will("max_tokens", _text("half a"))
    assert _claude().write("", "q", TOOLS).text == "half a\n(cut: too long)"


def test_a_small_job_gets_a_small_limit_and_still_a_look_up(api: Api) -> None:
    api.will("tool_use", _call("disk"), tokens_in=5000)
    api.will("end_turn", _text("The disk."))
    claude = _claude(max_usd=5)
    claude.spend_at_most(0.20)
    claude.write("Be short.", "Why?", TOOLS)
    assert [asked["tool_choice"]["type"] for asked in api.asked] == ["auto", "auto"]
    assert api.asked[0]["max_tokens"] == c.SMALL_OUTPUT and claude.settings.max_usd == 0.20
