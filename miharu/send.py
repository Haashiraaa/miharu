"""Sends one message through the notifiers in miharu.toml."""

from __future__ import annotations

from miharu.exceptions.errors import SendFailed
from miharu.logger import logger, report_error
from miharu.notifiers import Console, Email, Telegram  # noqa: F401  (importing registers them)
from miharu.notifiers.base import Notifier
from miharu.schemas import Config

SENT = "sent"


def notifiers(config: Config) -> list[Notifier]:
    return [Notifier.from_choice(choice) for choice in config.notifiers]


def deliver(notifier: Notifier, subject: str, body: str) -> str:
    try:
        notifier.send(subject, body)
    except SendFailed as exc:
        logger.error(f"{notifier.name}: {exc}")
        return f"failed: {exc}"
    except Exception as exc:
        report_error(f"{notifier.name} failed", exc, context=f"send: {notifier.name}")
        return f"failed: {type(exc).__name__}"
    return SENT


def tell(config: Config, subject: str, body: str, *, first_only: bool = False) -> list[tuple[str, str]]:
    """Send on every channel or, with first_only, until one works. Returns (channel, "sent" or
    what went wrong) for each one tried. One channel failing never stops the next."""
    results: list[tuple[str, str]] = []
    for notifier in notifiers(config):
        result = deliver(notifier, f"[{config.name}] {subject}", body)
        results.append((notifier.name, result))
        if first_only and result == SENT:
            break
    return results


def arrived(results: list[tuple[str, str]]) -> bool:
    return any(result == SENT for _, result in results)


def describe(results: list[tuple[str, str]]) -> str:
    return ", ".join(f"{name}: {result}" for name, result in results) or "no notifier is set up"
