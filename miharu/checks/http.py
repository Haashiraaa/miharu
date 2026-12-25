"""A web address answers with a success code."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

import requests

from miharu.checks.base import Check
from miharu.schemas import HttpSettings, Problems, State


class Http(Check):
    """Goes straight to the address, past any proxy set for the server."""

    name = "http"
    settings_model = HttpSettings
    settings: HttpSettings

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        parts = urlsplit(self.settings.url)
        shown = f"{parts.hostname}{f':{parts.port}' if parts.port else ''}{parts.path}"
        if wrong := self.problem():
            return {shown: f"{shown} {wrong}."}
        return {}

    def problem(self) -> str | None:
        try:
            with requests.Session() as session:
                session.trust_env = False
                code = session.get(self.settings.url, timeout=self.settings.timeout).status_code
        except requests.RequestException as exc:
            # only the type: the message can hold a login written in the address
            return f"does not answer ({type(exc).__name__})"
        return f"answers with an error ({code})" if code >= 400 else None
