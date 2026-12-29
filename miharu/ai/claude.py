"""Claude, through the Anthropic API. Needs `pip install "miharu[claude]"` and an API key."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from miharu.ai.base import AI, use
from miharu.exceptions.errors import AIFailed, ConfigError
from miharu.schemas import Answer, ClaudeSettings, Tool

if TYPE_CHECKING:
    from anthropic import Anthropic
    from anthropic.types.beta import BetaMessage, BetaUsage

TIMEOUT_S = 300
FALLBACK_BETA = "server-side-fallback-2026-07-01"
CACHE_READ, CACHE_WRITE = 0.1, 1.25  # of the input price
SMALL_OUTPUT, SMALL_TURNS = 4000, 8  # of a small job: room for look-ups under a low limit
LAST = "No more look-ups are left. Write the report now from what you have."


def connect(api_key: str) -> Anthropic:
    try:
        from anthropic import Anthropic
    except ImportError:
        raise ConfigError('the claude plug-in needs: pip install "miharu[claude]"') from None
    return Anthropic(api_key=api_key, timeout=TIMEOUT_S)


def schema(tool: Tool) -> dict[str, Any]:
    given = tool.settings.model_json_schema()
    return {"name": tool.name, "description": tool.description, "input_schema": given}


def prompt_tokens(usage: BetaUsage) -> int:
    cached = (usage.cache_read_input_tokens or 0) + (usage.cache_creation_input_tokens or 0)
    return usage.input_tokens + cached


class Claude(AI):
    """Asks, runs the look-ups Claude wants, and asks again, until it writes its answer."""

    name = "claude"
    settings_model = ClaudeSettings
    settings: ClaudeSettings

    def spend_at_most(self, usd: float) -> None:
        super().spend_at_most(usd)
        output = min(self.settings.max_output, SMALL_OUTPUT)
        turns = min(self.settings.max_turns, SMALL_TURNS)
        self.settings = self.settings.model_copy(update={"max_output": output, "max_turns": turns})

    def write(self, instructions: str, question: str, tools: list[Tool]) -> Answer:
        client = connect(self.settings.api_key.get_secret_value())
        # only ever added to: Claude's thinking is tied to the conversation it was written in
        messages: list[Any] = [{"role": "user", "content": question}]
        spent, last = 0.0, False
        for turn in range(1, self.settings.max_turns + 1):
            last = last or turn == self.settings.max_turns
            reply = self.ask(client, instructions, messages, tools, last=last)
            spent += self.cost(reply.usage)
            if reply.stop_reason != "tool_use":
                return Answer(finished(reply), spent)
            messages.append({"role": "assistant", "content": reply.content})
            last = turn + 1 >= self.settings.max_turns or not self.affords_more(reply.usage, spent)
            messages.append({"role": "user", "content": results(reply, tools, last=last)})
        raise AIFailed("Claude kept looking things up and wrote no report")

    def ask(self, client: Anthropic, instructions: str, messages: list[Any], tools: list[Tool], *, last: bool) -> BetaMessage:
        from anthropic import AnthropicError, APIStatusError

        try:
            return client.beta.messages.create(
                model=self.settings.model,
                max_tokens=self.settings.max_output,
                system=instructions,
                messages=messages,
                tools=[schema(tool) for tool in tools],  # type: ignore[arg-type]
                tool_choice={"type": "none" if last else "auto"},  # type: ignore[arg-type]
                output_config={"effort": self.settings.effort},
                cache_control={"type": "ephemeral"},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except APIStatusError as exc:
            raise AIFailed(f"Claude answered {exc.status_code} ({type(exc).__name__})") from exc
        except AnthropicError as exc:
            raise AIFailed(f"Claude could not be reached ({type(exc).__name__})") from exc

    def cost(self, usage: BetaUsage) -> float:
        """In dollars, from the prices in the settings: an estimate, not the bill."""
        read = (usage.cache_read_input_tokens or 0) * CACHE_READ
        written = (usage.cache_creation_input_tokens or 0) * CACHE_WRITE
        tokens_in = usage.input_tokens + read + written
        return (tokens_in * self.settings.price_in + usage.output_tokens * self.settings.price_out) / 1e6

    def affords_more(self, usage: BetaUsage, spent: float) -> bool:
        """Whether one more look-up still leaves room for the report. Counts both requests at
        their worst: nothing cached, and as long an answer as is allowed."""
        ask = prompt_tokens(usage) * CACHE_WRITE * self.settings.price_in
        worst = (ask + self.settings.max_output * self.settings.price_out) / 1e6
        return spent + 2 * worst <= self.settings.max_usd


def finished(reply: BetaMessage) -> str:
    text = "\n".join(b.text for b in reply.content if b.type == "text").strip()
    if reply.stop_reason == "end_turn" and text:
        return text
    if reply.stop_reason == "max_tokens" and text:
        return f"{text}\n(cut: too long)"
    raise AIFailed(f"Claude wrote no report (it stopped with: {reply.stop_reason})")


def results(reply: BetaMessage, tools: list[Tool], *, last: bool) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for block in reply.content:
        if block.type == "tool_use":
            found, worked = use(tools, block.name, block.input)
            blocks.append(
                {"type": "tool_result", "tool_use_id": block.id, "content": found, "is_error": not worked}
            )
    if last:
        blocks.append({"type": "text", "text": LAST})
    return blocks
