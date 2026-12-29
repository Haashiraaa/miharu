"""A number of your own: what a command prints."""

from __future__ import annotations

import math
import subprocess

from miharu.meters.base import Meter
from miharu.schemas import CommandMeterSettings, Measure, State


class Command(Meter):
    name = "command"
    settings_model = CommandMeterSettings
    settings: CommandMeterSettings

    def measure(self, state: State) -> list[Measure]:
        s = self.settings
        done = subprocess.run(
            s.command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=s.timeout
        )
        try:
            value = float(done.stdout.strip())
        except ValueError:
            value = math.nan
        if done.returncode or not math.isfinite(value):
            raise ValueError(f"the command for {s.label!r} printed no number (exit code {done.returncode})")
        return [Measure(s.label, value, s.unit, least=s.least, share=0.5, tell=s.tell)]
