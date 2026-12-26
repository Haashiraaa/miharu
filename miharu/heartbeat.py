"""Tells a service outside this server that miharu is still watching.

When the whole server is off, nothing on it can send an email. So after every run of the alarm
that went well, miharu opens one web address of a service such as healthchecks.io. When that stops
happening, the service tells you. The address is MIHARU_HEARTBEAT_URL in .env, and nothing about
your server is sent with it.
"""

from __future__ import annotations

import requests

from miharu.config.settings import get_settings
from miharu.logger import logger
from miharu.send import SENT

TIMEOUT_S = 10


def ping(url: str) -> str:
    """ "sent", or what went wrong. Never says the address: whoever has it can fake the signal."""
    try:
        answer = requests.get(url, timeout=TIMEOUT_S)
    except (requests.RequestException, ValueError) as exc:
        return f"failed: no answer from that address ({type(exc).__name__})"
    if answer.status_code >= 400:
        return f"failed: that address answers with an error ({answer.status_code})"
    if "not found" in answer.text[:200].lower():  # healthchecks.io says so with a success code
        return "failed: the service does not know that address"
    return SENT


def beat() -> str | None:
    """Ping the address in .env. None when there is none."""
    if not (url := get_settings().heartbeat_url.get_secret_value()):
        return None
    if (result := ping(url)) != SENT:
        logger.warning(f"heartbeat {result}")
    return result
