"""Runs the checks and decides what to say, and when.

A problem is told once it was seen `confirm` runs in a row (a deploy's restart is not an alarm),
then again every `remind_hours`, and once more when it is over. What was seen and told is kept in
<data>/alarm.json.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from miharu.checks import Docker, Http, Systemd  # noqa: F401  (importing registers them)
from miharu.checks.base import Check
from miharu.daily_tests import DailyTests
from miharu.explain import Waiting, ask
from miharu.files import data_dir, load_json, save_json
from miharu.logger import logger, report_error
from miharu.normal import Normal, meters
from miharu.releases import ReleaseWatch, after
from miharu.schemas import AlarmConfig, Block, Config, Item, Message, Problems, State
from miharu.send import arrived, describe, tell
from miharu.watch import LogWatch

# ---------- looking ----------


def run_check(check: Check, services: list[str], state: State, now: datetime) -> Problems:
    """One check's problems, under keys of its own. A check that breaks is a problem too, and
    what it had found before still stands: not being able to look is not "working again"."""
    mine = f"{check.name}/"
    own_state = state.setdefault("checks", {}).setdefault(check.name, {})
    try:
        found = check.run(services, own_state, now)
    except Exception as exc:
        report_error(f"check {check.name} failed", exc, context=f"alarm: {check.name}")
        known = state.get("problems", {})
        before = {key: known[key]["text"] for key in known if key.startswith(mine)}
        return {**before, f"{mine}failed": f"The {check.name} check itself fails ({type(exc).__name__})."}
    return {mine + key: sentence for key, sentence in found.items()}


def look(config: Config, state: State, now: datetime) -> Problems:
    problems: Problems = {}
    checks = [Check.from_choice(choice) for choice in config.checks if config.services or choice.name != "systemd"]
    if config.containers and all(check.name != "docker" for check in checks):
        checks.append(Docker())
    if config.releases:  # first, so that what the others find can be linked to it
        checks.insert(0, ReleaseWatch(config.releases))
    if config.tests:
        checks.append(DailyTests(config.tests))
    if config.watch:
        checks.append(LogWatch(config.watch))
    if config.normal:
        checks.append(Normal(config.normal, meters(config), data_dir() / "normal.json", config.digest.keep_days))
    if config.explain:
        checks.append(Waiting())
    for check in checks:
        names = config.containers if check.name == "docker" else config.services
        problems |= run_check(check, list(names), state, now)
    return problems


# ---------- what to say, and when ----------


def is_due(entry: dict[str, Any], rules: AlarmConfig, now: datetime) -> bool:
    if entry["told_at"] is None:
        return entry["seen"] >= rules.confirm
    return now - datetime.fromisoformat(entry["told_at"]) >= timedelta(hours=rules.remind_hours)


def update(state: State, problems: Problems, rules: AlarmConfig, now: datetime) -> tuple[list[str], list[str]]:
    """Fold this run into the state. Returns the keys to tell about, and the keys that are over.
    A problem that ends before it was ever told is dropped without a word."""
    known: dict[str, dict[str, Any]] = state.setdefault("problems", {})
    gone = [key for key in known if key not in problems]
    over = [key for key in gone if known[key]["told_at"]]
    for key in set(gone) - set(over):
        del known[key]
    for key, sentence in problems.items():
        entry = known.setdefault(key, {"since": now.isoformat(), "seen": 0, "told_at": None})
        entry["text"] = sentence
        entry["seen"] += 1
    return [key for key in problems if is_due(known[key], rules, now)], over


def lead(words: str, link: str, end: str = "") -> str:
    return f"{words}{link}{end}" if link else ""


def subject(due: list[str], over: list[str]) -> str:
    """Nothing has stopped when only a number is far from usual."""
    only_numbers = all(key.startswith(f"{Normal.name}/") for key in due or over)
    if due:
        return "Something is not normal" if only_numbers else "Something has stopped working"
    return "Back to normal" if only_numbers else "Working again"


def message(config: Config, state: State, due: list[str], over: list[str], now: datetime) -> Message:
    """One message covering everything there is to say."""
    known = state["problems"]

    def minutes(key: str) -> int:
        return int((now - datetime.fromisoformat(known[key]["since"])).total_seconds() // 60)

    def link(key: str) -> str:
        return after(config, datetime.fromisoformat(known[key]["since"]))

    lines = [f"- {known[key]['text']} (for {minutes(key)} min){lead(' It began ', link(key), '.')}" for key in due]
    if over:
        lines += ([""] if due else []) + [f"{subject([], over)}:"]
        lines += [f"- {known[key]['text']}" for key in over]
    bad = tuple(Item(known[key]["text"], f"For {minutes(key)} min{lead(', began ', link(key))}", tone="bad") for key in due)
    good = tuple(Item(known[key]["text"], f"Over now. It lasted {minutes(key)} min", tone="good") for key in over)
    blocks = [Block(items=bad)] if due else []
    if over:
        blocks.append(Block(subject([], over) if due else "This was wrong, and is over now", items=good, tone="good"))
    return Message(
        subject(due, over),
        "\n".join(lines),
        kind="Alarm" if due else "All clear",
        tone="bad" if due else "good",
        blocks=tuple(blocks),
    )


def mark_told(state: State, due: list[str], over: list[str], now: datetime) -> None:
    """Only after a message got through, so one that failed is tried again on the next run."""
    for key in due:
        state["problems"][key]["told_at"] = now.isoformat()
    for key in over:
        del state["problems"][key]


# ---------- the run ----------


def run(config: Config, path: Path, now: datetime) -> bool:
    """One look. False when there was something to say and no channel took it."""
    state = load_json(path) or {}  # first run, or a damaged file: start again, never stop watching
    problems = look(config, state, now)
    due, over = update(state, problems, config.alarm, now)
    for sentence in problems.values():
        logger.warning(sentence)
    told = True
    if due or over:
        results = tell(config, message(config, state, due, over, now))
        logger.info(f"alarm sent: {describe(results)}")
        if told := arrived(results):
            ask(config, {key: problems[key] for key in due if not state["problems"][key]["told_at"]}, now)
            mark_told(state, due, over, now)
    save_json(path, state)
    return told
