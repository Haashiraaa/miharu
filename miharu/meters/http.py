"""How long an address takes to answer. Each `http` check gets one of these by itself."""

from __future__ import annotations

import time

import requests

from miharu.checks.http import get, shown
from miharu.meters.base import Meter
from miharu.schemas import HttpSettings, Measure, State


class AnswerTime(Meter):
    name = "http"
    settings_model = HttpSettings
    settings: HttpSettings

    def measure(self, state: State) -> list[Measure]:
        start = time.monotonic()
        try:
            get(self.settings.url, self.settings.timeout)
        except requests.RequestException:  # the check tells about that
            return []
        ms = (time.monotonic() - start) * 1000
        return [Measure(f"Answer time of {shown(self.settings.url)}", ms, " ms", least=200, share=1)]
