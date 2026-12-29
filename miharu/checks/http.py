"""A web address answers with a success code."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

import requests

from miharu.checks.base import Check
from miharu.schemas import HttpSettings, Problems, State


def shown(url: str) -> str:
    """The address without a login or a key in it."""
    parts = urlsplit(url)
    return f"{parts.hostname}{f':{parts.port}' if parts.port else ''}{parts.path}"


def get(url: str, timeout: float) -> int:
    """The status code of the answer."""
    with requests.Session() as session:
        session.trust_env = False  # past any proxy set for the server
        return session.get(url, timeout=timeout).status_code


class Http(Check):
    name = "http"
    settings_model = HttpSettings
    settings: HttpSettings

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        if wrong := self.problem():
            address = shown(self.settings.url)
            return {address: f"{address} {wrong}."}
        return {}

    def problem(self) -> str | None:
        try:
            code = get(self.settings.url, self.settings.timeout)
        except requests.RequestException as exc:
            # only the type: the message can hold a login written in the address
            return f"does not answer ({type(exc).__name__})"
        return f"answers with an error ({code})" if code >= 400 else None
