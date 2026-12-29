"""Sends one message through the notifiers in miharu.toml."""

from __future__ import annotations

from dataclasses import replace

from miharu.exceptions.errors import SendFailed
from miharu.logger import logger, report_error
from miharu.notifiers import Console, Email  # noqa: F401  (importing registers them)
from miharu.notifiers.base import Notifier
from miharu.schemas import Config, Message

SENT = "sent"


def notifiers(config: Config) -> list[Notifier]:
    return [Notifier.from_choice(choice) for choice in config.notifiers]


def deliver(notifier: Notifier, message: Message) -> str:
    try:
        notifier.deliver(message)
    except SendFailed as exc:
        logger.error(f"{notifier.name}: {exc}")
        return f"failed: {exc}"
    except Exception as exc:
        report_error(f"{notifier.name} failed", exc, context=f"send: {notifier.name}")
        return f"failed: {type(exc).__name__}"
    return SENT


def tell(config: Config, message: Message, *, first_only: bool = False) -> list[tuple[str, str]]:
    """Send on every channel or, with first_only, until one works. Returns (channel, "sent" or
    what went wrong) for each one tried. One channel failing never stops the next."""
    message = replace(message, subject=f"[{config.name}] {message.subject}", title=message.title or message.subject, app=config.name)
    results: list[tuple[str, str]] = []
    for notifier in notifiers(config):
        result = deliver(notifier, message)
        results.append((notifier.name, result))
        if first_only and result == SENT:
            break
    return results


def arrived(results: list[tuple[str, str]]) -> bool:
    return any(result == SENT for _, result in results)


def describe(results: list[tuple[str, str]]) -> str:
    return ", ".join(f"{name}: {result}" for name, result in results) or "no notifier is set up"
