"""Reads the new log lines every minute, and tells about an error it has never seen before or one
that comes far more often than usual.

An error is not a state that ends, so there is no "working again" here: each kind is told once,
then it is known. What is known, how often each kind came in the last hour and what still has to
be told are kept in <data>/watch.json. Kinds are the same as in the daily summary, so the first
run learns them from the saved days, and from the last 24 hours, without a word.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from miharu.checks.base import Check
from miharu.digest import saved_days
from miharu.exceptions.errors import SourceError
from miharu.explain import ask
from miharu.files import data_dir, load_json, save_json
from miharu.logger import logger, report_error
from miharu.releases import after
from miharu.schemas import (
    Block,
    Config,
    Item,
    LogLine,
    Message,
    Problems,
    State,
    Summary,
    WatchConfig,
)
from miharu.sections.counts import MIN_DAYS
from miharu.send import arrived, describe, tell
from miharu.sources import Journald  # noqa: F401  (importing registers it)
from miharu.sources.base import Source
from miharu.text import Cleaner

LEARN = timedelta(hours=24)  # read quietly on the first run
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
READ_S = 45  # seconds of reading in one run: the timer stops the job after 120
MAX_KNOWN = 3000  # kinds remembered, the ones seen last
MAX_KINDS = 500  # waiting to be told, or counted for the last hour, at once
EXAMPLE = 300  # characters
FAILED_RUNS = 2  # in a row before the alarm is given a problem


def state_file() -> Path:
    return data_dir() / "watch.json"


# ---------- reading ----------


class Reading:
    """Goes through the new lines and notes in the state what they say."""

    def __init__(self, config: Config, rules: WatchConfig, state: State, now: datetime) -> None:
        self.cleaner = Cleaner(config.clean, config.alike)
        self.skip = [re.compile(pattern) for pattern in config.digest.skip]
        self.levels = ("ERROR", "CRITICAL", "WARNING") if rules.warnings else ("ERROR", "CRITICAL")
        self.state = state
        self.now = now

    def go(self, lines: Iterable[LogLine], *, quiet: bool = False) -> None:
        """`quiet` only learns. Stops after READ_S and leaves out the rest: falling behind for
        good would be worse."""
        stop = time.monotonic() + READ_S
        for line in lines:
            self.see(line, quiet)
            self.state["at"] = line.at.isoformat()
            if time.monotonic() > stop:
                logger.warning(f"more log lines than can be read in {READ_S} s: some were left out")
                self.state["at"] = self.now.isoformat()
                return

    def see(self, line: LogLine, quiet: bool) -> None:
        cleaned = LogLine(line.at, line.service, self.cleaner.clean(line.message))
        found = self.cleaner.issue(cleaned)
        if found is None or any(pattern.search(cleaned.message) for pattern in self.skip):
            return
        level, kind = found
        is_new = kind not in self.state["known"]
        self.state["known"][kind] = line.at.date().isoformat()
        if quiet or level not in self.levels:
            return
        self.count(kind, cleaned)
        pending = self.state["pending"]
        if is_new and len(pending) < MAX_KINDS:
            pending[kind] = {**entry(cleaned), "count": 0}
        if kind in pending and "usual" not in pending[kind]:
            pending[kind]["count"] += 1

    def count(self, kind: str, line: LogLine) -> None:
        recent = self.state["recent"]
        if kind not in recent and len(recent) >= MAX_KINDS:
            return
        minutes = recent.setdefault(kind, {**entry(line), "minutes": {}})["minutes"]
        minute = line.at.replace(second=0, microsecond=0).isoformat()
        minutes[minute] = minutes.get(minute, 0) + 1


def entry(line: LogLine) -> dict[str, Any]:
    return {"service": line.service, "first": f"{line.at:%H:%M}", "at": line.at.isoformat(), "says": line.message[:EXAMPLE]}


def fresh(state: State, config: Config, now: datetime) -> bool:
    """Fill in what is missing in the state. True on the first run, which has to learn."""
    for name in ("known", "recent", "pending", "jumped"):
        state.setdefault(name, {})
    if "at" in state:
        return False
    yesterday = (now - DAY).date().isoformat()
    days = saved_days(data_dir() / "digest", now.date(), config.digest.keep_days)
    state["known"] = {kind: yesterday for day in days if day for kind in day["issues"]}
    state["at"] = (now - LEARN).isoformat()
    return True


def read(config: Config, rules: WatchConfig, state: State, now: datetime) -> None:
    learning = fresh(state, config, now)
    at = min(datetime.fromisoformat(state["at"]), now)
    if not learning:  # after a pause of the timer, what is long over is left to the summary
        at = max(at, now - HOUR)
    source = Source.from_choice(config.source)
    lines = source.since(at, now, list(config.services))
    Reading(config, rules, state, now).go(lines, quiet=learning)


# ---------- far more than usual ----------


def in_the_last_hour(state: State, now: datetime) -> dict[str, int]:
    """How often each kind came. Older minutes are dropped on the way."""
    recent, totals = state["recent"], {}
    for kind in list(recent):
        minutes = recent[kind]["minutes"]
        kept = {m: n for m, n in minutes.items() if now - datetime.fromisoformat(m) <= HOUR}
        recent[kind]["minutes"] = kept
        if kept:
            totals[kind] = sum(kept.values())
        else:
            del recent[kind]
    return totals


def usual(kind: str, days: list[Summary]) -> float:
    """A day's average, over the days saved."""
    return sum(day["issues"].get(kind, {}).get("count", 0) for day in days) / len(days)


def jumps(config: Config, rules: WatchConfig, state: State, now: datetime) -> None:
    """Note the kinds that came far more often in an hour than on a usual whole day: each at most
    once in 24 hours. Needs a few saved days, like the summary's own jumps."""
    told = state["jumped"]
    state["jumped"] = told = {k: at for k, at in told.items() if now - datetime.fromisoformat(at) < DAY}
    totals = in_the_last_hour(state, now)
    many = [k for k, n in totals.items() if n >= rules.at_least and k not in {*told, *state["pending"]}]
    if not many:  # nearly always, and then the saved days are not even opened
        return
    saved = saved_days(data_dir() / "digest", now.date(), config.digest.keep_days)
    days = [day for day in saved if day]
    if len(days) < MIN_DAYS:
        return
    for kind in many:
        if totals[kind] >= rules.jump * (normal := usual(kind, days)):
            found = {name: state["recent"][kind][name] for name in ("service", "first", "says")}
            state["pending"][kind] = {**found, "count": totals[kind], "usual": normal}
            state["pending"][kind]["at"] = now.isoformat()  # no single moment began it: the hour that ends now
            told[kind] = now.isoformat()


# ---------- telling ----------


def by_count(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(found, key=lambda e: -e["count"])


def sentence(e: dict[str, Any]) -> str:
    return f"{e['service']}, {how_often(e)}: {e['says']}"


def rows(found: list[dict[str, Any]], shown: int) -> list[str]:
    ranked = by_count(found)
    lines = [f"- {sentence(e)}" for e in ranked[:shown]]
    return lines + ([f"- and {len(ranked) - shown} more kinds"] if len(ranked) > shown else [])


def items(found: list[dict[str, Any]], shown: int) -> tuple[Item, ...]:
    listed = [Item(e["service"], how_often(e), log=e["says"], tone="warn") for e in by_count(found)[:shown]]
    return (*listed, *([Item(f"and {len(found) - shown} more kinds")] if len(found) > shown else []))


def how_often(e: dict[str, Any]) -> str:
    link = f", {e['after']}" if "after" in e else ""
    if "usual" in e:
        return f"x{e['count']} in an hour, usually about {e['usual']:.1f} a day{link}"
    return f"x{e['count']} since {e['first']} UTC{link}"


def link(config: Config, pending: dict[str, dict[str, Any]]) -> None:
    """Note with each kind which release it came after, if one was put on shortly before."""
    for e in pending.values():
        if "at" in e and (found := after(config, datetime.fromisoformat(e["at"]))):
            e["after"] = found


def message(pending: dict[str, dict[str, Any]], shown: int) -> Message:
    new = [e for e in pending.values() if "usual" not in e]
    more = [e for e in pending.values() if "usual" in e]
    parts, blocks = [], []
    if new:
        blocks.append(Block("Never seen before in the saved days", items=items(new, shown), tone="warn"))
        parts.append("\n".join(["Never seen before in the saved days:", *rows(new, shown)]))
    if more:
        blocks.append(Block("Far more often than usual", items=items(more, shown), tone="warn"))
        parts.append("\n".join(["Far more often than usual:", *rows(more, shown)]))
    subject = "Far more errors than usual"
    if new:
        subject = "New problem in the logs" if len(new) == 1 else f"{len(new)} new problems in the logs"
    return Message(subject, "\n\n".join(parts), kind="In the logs", tone="warn", blocks=tuple(blocks))


def tell_pending(config: Config, rules: WatchConfig, state: State, now: datetime) -> bool:
    """False when there was something to say and no channel took it: it is kept for the next run."""
    last = state.get("told_at")
    wait = timedelta(minutes=rules.wait_minutes)
    if not state["pending"] or (last and now - datetime.fromisoformat(last) < wait):
        return True
    link(config, state["pending"])
    results = tell(config, message(state["pending"], config.digest.shown))
    logger.info(f"new problems sent: {describe(results)}")
    if not arrived(results):
        return False
    ask(config, {f"log/{kind}": sentence(e) for kind, e in state["pending"].items()}, now)
    state["pending"], state["told_at"] = {}, now.isoformat()
    return True


# ---------- the run ----------


def forget(state: State, now: datetime, keep_days: int) -> None:
    """Kinds last seen before the oldest saved day are new again when they come back."""
    oldest = (now - keep_days * DAY).date().isoformat()
    kept = sorted(((day, kind) for kind, day in state["known"].items() if day >= oldest), reverse=True)
    state["known"] = {kind: day for day, kind in kept[:MAX_KNOWN]}


def run(config: Config, rules: WatchConfig, now: datetime) -> bool:
    """One look. The failed runs are counted before anything is read, so that a run that is
    stopped halfway counts too; the alarm tells about them (LogWatch)."""
    path = state_file()
    state = load_json(path) or {}
    failed = state.get("failed", 0) + 1
    save_json(path, {**state, "failed": failed})
    try:
        read(config, rules, state, now)
        jumps(config, rules, state, now)
    except SourceError as exc:
        logger.error(f"watch: {exc}")
        return True
    except Exception as exc:
        report_error("the new log lines could not be read", exc, context="watch")
        return True
    forget(state, now, config.digest.keep_days)
    state["failed"] = 0
    save_json(path, state)  # before sending, which can take long or be stopped
    told = tell_pending(config, rules, state, now)
    save_json(path, state)
    return told


class LogWatch(Check):
    """Added to the alarm by itself when [watch] is there."""

    name = "log-watch"
    settings_model = WatchConfig
    settings: WatchConfig

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        if (load_json(state_file()) or {}).get("failed", 0) < FAILED_RUNS:
            return {}
        return {"failed": "The new log lines can't be read, so new errors would go unnoticed. See: journalctl -u miharu-alarm"}
