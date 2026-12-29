"""Learns what is usual for the server's numbers, and says when one is far from it.

Every minute each meter is read. The average of each hour is kept in <data>/normal.json for as long
as the daily summaries. "Usual" is the range of those averages around the same time of day, on the
days before: a nightly backup is usual at night and not at noon. There is no model behind it, so
that the message can say what was expected.

A disk gets two more: it is almost full, or it will be full in a few days at the pace it grows.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from miharu.checks.base import Check
from miharu.files import data_dir, load_json, save_json
from miharu.logger import report_error
from miharu.meters import AnswerTime, Cpu, Disk, Memory
from miharu.meters.base import Meter
from miharu.schemas import Config, Measure, NormalConfig, Problems, State

MIN_DAYS = 3  # with this time of day in them, before anything is called unusual
ODD_DAY_FROM = 5  # days: from here on, one odd day does not widen what is usual
MIN_LOOKS = 10  # in an hour, for its average to count
WINDOW = 7  # days back that a disk's growth is looked at
Hours = dict[str, dict[str, float]]  # label -> hour -> average
Range = tuple[float, float]


def meters(config: Config) -> list[Meter]:
    """The built-in ones, one for each http check, and yours."""
    answers = [AnswerTime(c.settings) for c in config.checks if c.name == "http"]
    return [Disk(), Memory(), Cpu(), *answers, *(Meter.from_choice(c) for c in config.meters)]


def hour_of(at: datetime) -> str:
    return f"{at:%Y-%m-%dT%H}"


def said(value: float, unit: str) -> str:
    return f"{value:.0f}{unit}" if abs(value) >= 10 or value == int(value) else f"{value:.1f}{unit}"


# ---------- learning ----------


def note(state: State, measure: Measure, now: datetime, minutes: int) -> float | None:
    """Remember this look. Returns the middle value of the last minutes, so that one odd look
    says nothing, or None while there are too few."""
    sums = state["hour"]["sums"].setdefault(measure.label, [0.0, 0])
    sums[0] += measure.value
    sums[1] += 1
    since = now - timedelta(minutes=minutes)
    kept = [row for row in state["recent"].get(measure.label, []) if datetime.fromisoformat(row[0]) > since]
    state["recent"][measure.label] = kept = [*kept, [now.isoformat(), round(measure.value, 3)]]
    return median(row[1] for row in kept) if len(kept) * 2 > minutes else None


def close_hour(state: State, hours: Hours, now: datetime, keep_days: int) -> bool:
    """When a new hour begins, add the last one's averages. True when `hours` changed."""
    current = state.setdefault("hour", {"at": hour_of(now), "sums": {}})
    if current["at"] == hour_of(now):
        return False
    for label, (total, looks) in current["sums"].items():
        if looks >= MIN_LOOKS:
            hours.setdefault(label, {})[current["at"]] = round(total / looks, 3)
    state["hour"] = {"at": hour_of(now), "sums": {}}
    oldest = hour_of(now - timedelta(days=keep_days))
    for label in list(hours):
        hours[label] = {at: value for at, value in hours[label].items() if at >= oldest}
        if not hours[label]:
            del hours[label]
    return True


def usual(known: dict[str, float], now: datetime) -> Range | None:
    """The lowest and highest hour around this time of day, over the days before."""
    days: list[list[float]] = []
    at = now - timedelta(days=1)
    while known and hour_of(at + timedelta(hours=1)) >= min(known):
        around = (hour_of(at + timedelta(hours=h)) for h in (-1, 0, 1))
        if found := [known[hour] for hour in around if hour in known]:
            days.append(found)
        at -= timedelta(days=1)
    if len(days) < MIN_DAYS:
        return None
    odd = 1 if len(days) >= ODD_DAY_FROM else 0
    lows = sorted(min(found) for found in days)
    highs = sorted((max(found) for found in days), reverse=True)
    return lows[odd], highs[odd]


# ---------- judging ----------


def is_unusual(m: Measure, value: float, normal: Range, *, already: bool) -> bool:
    """Whether it is outside what is usual by a clear margin. Once it is, half the margin is
    enough to stay so, or a number on the edge would come and go."""
    low, high = normal
    part = 0.5 if already else 1.0
    above = high + part * max(m.least, abs(high) * m.share)
    below = low - part * max(m.least, abs(low) * (1 - 1 / (1 + m.share)))
    return (m.tell != "low" and value > above) or (m.tell != "high" and value < below)


def growth_a_day(known: dict[str, float], value: float, now: datetime) -> float | None:
    """The slower of its pace over a day and over the week: a disk that filled up once and
    stopped, or that is emptied every night, is not on its way to full."""
    day = known.get(hour_of(now - timedelta(days=1)))
    if day is None:
        return None
    paces = [value - day]
    for back in range(WINDOW, 1, -1):
        if (then := known.get(hour_of(now - timedelta(days=back)))) is not None:
            paces.append((value - then) / back)
            break
    return min(paces)


def in_about(days: float) -> str:
    if days < 1:
        return f"about {max(1, round(days * 24))} hours"
    return "about a day" if round(days) == 1 else f"about {round(days)} days"


def judge(m: Measure, value: float, known: dict[str, float], now: datetime, rules: NormalConfig, *, already: bool) -> Problems:
    """At most one problem for a number, the most pressing one."""
    shown = said(value, m.unit)
    if m.almost is not None and value >= m.almost:
        return {f"almost:{m.label}": f"{m.label} is almost full: {shown}."}
    if m.fills and (pace := growth_a_day(known, value, now)) and pace > 0:
        if (left := (100 - value) / pace) <= rules.full_in_days:
            grows = f"it is at {shown} and grows by {said(pace, m.unit)} a day"
            return {f"filling:{m.label}": f"{m.label} will be full in {in_about(left)}: {grows}."}
    normal = usual(known, now)
    if normal and is_unusual(m, value, normal, already=already):
        between = f"{said(normal[0], m.unit)} to {said(normal[1], m.unit)}"
        return {f"unusual:{m.label}": f"{m.label} is at {shown}. Usual at this time of day: {between}."}
    return {}


# ---------- the check ----------


class Normal(Check):
    """Added to the alarm by itself when [normal] is there."""

    name = "normal"
    settings_model = NormalConfig
    settings: NormalConfig

    def __init__(self, rules: NormalConfig, meters: Iterable[Meter], path: Path, keep_days: int) -> None:
        super().__init__(rules)
        self.meters = list(meters)
        self.path = path
        self.keep_days = keep_days

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        hours: Hours = load_json(self.path) or {}
        if close_hour(state, hours, now, self.keep_days):
            save_json(self.path, hours)
        state.setdefault("recent", {})
        measures, problems = self.read(state)
        before, state["unusual"] = state.get("unusual", []), []
        for m in measures:
            value = note(state, m, now, self.settings.minutes)
            if value is None:
                continue
            found = judge(m, value, hours.get(m.label, {}), now, self.settings, already=m.label in before)
            if f"unusual:{m.label}" in found:
                state["unusual"].append(m.label)
            problems |= found
        labels = {m.label for m in measures}
        state["recent"] = {label: rows for label, rows in state["recent"].items() if label in labels}
        return problems

    def read(self, state: State) -> tuple[list[Measure], Problems]:
        """One meter that breaks never stops the others."""
        own: dict[str, Any] = state.setdefault("meters", {})
        measures: list[Measure] = []
        problems: Problems = {}
        for number, meter in enumerate(self.meters):
            try:
                measures += meter.measure(own.setdefault(f"{number}/{meter.name}", {}))
            except Exception as exc:
                report_error(f"meter {meter.name} failed", exc, context=f"normal: {meter.name}")
                why = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                problems[f"failed:{number}"] = f"The {meter.name} meter does not work: {why}."
        return measures, problems


# ---------- showing ----------


def numbers_text(config: Config, now: datetime) -> str:
    """The numbers of the last look beside what is usual, one row each."""
    state = ((load_json(data_dir() / "alarm.json") or {}).get("checks") or {}).get("normal") or {}
    hours: Hours = load_json(data_dir() / "normal.json") or {}
    rows = []
    for label, looks in state.get("recent", {}).items():
        normal = usual(hours.get(label, {}), now)
        between = f"usual at this time {said(normal[0], '')} to {said(normal[1], '')}" if normal else "still learning"
        rows.append(f"{label}: {said(looks[-1][1], '')} ({between})")
    return "\n".join(rows) or "nothing measured yet"
