"""The AI looks into a new problem straight away, and sends the likely cause as a second message.

The alarm never waits for it: it sends its own message first and leaves a file in
<data>/explain/waiting/. Another job, `miharu jobs explain`, picks the files up a minute later. So
an AI that is slow, down or out of money can't hold up or stop an alarm.

What it may spend in a day is counted in <data>/explain/state.json, before the AI is asked: a run
that is stopped halfway counts as if it had cost the most it may.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from miharu.ai.base import AI
from miharu.analysis import FORM, RULES, blocks, note, tidy
from miharu.checks.base import Check
from miharu.exceptions.errors import AIFailed, SourceError
from miharu.files import data_dir, load_json, save_json
from miharu.live import Logs, services_text, summary_text
from miharu.logger import logger, report_error
from miharu.lookup import make, tools
from miharu.normal import numbers_text
from miharu.releases import releases_text
from miharu.schemas import (
    Block,
    Config,
    ExplainConfig,
    Item,
    Message,
    OneDay,
    Problems,
    ReportConfig,
    State,
    Tool,
)
from miharu.send import arrived, describe, tell
from miharu.text import Cleaner

MAX_WAITING = 20  # files; what comes on top in a disaster is not explained
MAX_PROBLEMS = 8  # in one explanation
TOO_OLD = timedelta(hours=1)  # an explanation this late helps nobody
STUCK = timedelta(minutes=30)  # longer than one run may take
AGAIN = timedelta(hours=24)  # before the same problem is explained, or the same excuse is told, again
BEFORE = timedelta(minutes=10)  # of the log before the alarm, given at the start
MAX_ROWS, MAX_LOG = 400, 12_000  # lines and characters of it, the last ones

INSTRUCTIONS = f"""\
You watch an app for its owner, who runs it alone. An alarm was just sent to their phone. Find out
why it happened, with the look-ups you have, and say what to do now. They read this standing up, in
the middle of something else, so be quick: look at the log just before the problem began, then at
what else the first clue points to, and stop when you know enough.

{RULES}

Write in simple words, under 1200 characters, without Markdown. Use exactly this form for each
problem, with an empty line between two. Alarms with one cause are one problem:

{FORM}"""


def folder() -> Path:
    return data_dir() / "explain"


def waiting() -> list[Path]:
    return sorted((folder() / "waiting").glob("*.json"))


# ---------- asking for one: runs inside the alarm ----------


def ask(config: Config, problems: Problems, now: datetime) -> None:
    """Leave the problems for the next `jobs explain`. Never raises: the alarm goes first."""
    if not config.explain or not problems:
        return
    try:
        if len(waiting()) < MAX_WAITING:
            name = f"{now:%Y%m%dT%H%M%S%f}.json"
            save_json(folder() / "waiting" / name, {"at": now.isoformat(), "problems": problems})
    except Exception as exc:
        report_error("no explanation could be asked for", exc, context="explain")


class Waiting(Check):
    """Added to the alarm by itself when [explain] is there: nobody may be picking the files up."""

    name = "explain"

    def run(self, services: list[str], state: State, now: datetime) -> Problems:
        files = waiting()
        asked = load_json(files[0]) if files else None
        if not asked or now - datetime.fromisoformat(asked["at"]) < STUCK:
            return {}
        return {"waiting": "Explanations are asked for but not made. Is their timer there? Run: miharu setup timers --install"}


# ---------- what to explain ----------


def collect(state: State, now: datetime) -> Problems:
    """Everything that waits, as one question. The files go first: better no explanation than one
    that is paid for again every minute."""
    found: Problems = {}
    for path in waiting():
        asked = load_json(path)
        path.unlink(missing_ok=True)
        if asked and now - datetime.fromisoformat(asked["at"]) < TOO_OLD:
            found |= asked["problems"]
    known = state.get("explained", {})
    state["explained"] = known = {k: at for k, at in known.items() if now - datetime.fromisoformat(at) < AGAIN}
    new = {key: says for key, says in found.items() if key not in known and not key.startswith("explain/")}
    return dict(list(new.items())[:MAX_PROBLEMS])


# ---------- money ----------


def spent_today(state: State, now: datetime) -> float:
    if state.get("day") != now.date().isoformat():
        state["day"], state["usd"] = now.date().isoformat(), 0.0
    return state["usd"]


# ---------- the question ----------


def log_before(logs: Logs, now: datetime) -> str:
    start = now - BEFORE
    if start.date() < now.date():  # just after midnight: what is of today will do
        start = now.replace(hour=0, minute=0)
    try:
        rows = deque((r for r in logs.rows(now.date(), "", f"{start:%H:%M}") if r[:5] >= f"{start:%H:%M}"), MAX_ROWS)
    except (ValueError, SourceError) as exc:
        return f"could not be read: {exc}"
    return "\n".join(rows)[-MAX_LOG:] or "nothing was logged"


def services_now(config: Config) -> str:
    try:
        return services_text(config)
    except ValueError as exc:
        return str(exc)


def question(config: Config, report: ReportConfig, logs: Logs, problems: Problems, now: datetime) -> str:
    parts = [
        f"The app is called {config.name}. {report.about}".strip(),
        f"It is {now:%Y-%m-%d %H:%M}. All times are UTC.",
        "The alarm said:\n" + "\n".join(f"- {logs.cleaner.clean(says)}" for says in problems.values()),
        f"<services>\n{services_now(config)}\n</services>",
        *([f"<numbers>\n{numbers_text(config, now)}\n</numbers>"] if config.normal else []),
        *([f"<releases>\n{releases_text()}\n</releases>"] if config.releases else []),
        f'<log what="the last {BEFORE.seconds // 60} minutes">\n{log_before(logs, now)}\n</log>',
    ]
    if report.commands:
        names = "; ".join(f"{name} runs `{' '.join(cmd)}`" for name, cmd in report.commands.items())
        parts.append(f"Commands: {names}.")
    return "\n\n".join(parts)


def look_ups(report: ReportConfig, logs: Logs) -> list[Tool]:
    def summary(given: OneDay) -> str:
        """The kinds of error and warning of one day, how often each came, and between which times.
        Today is the day so far. Use it to see whether a problem is new."""
        return summary_text(given.day, logs.summary(given.day))

    return [make("summary", OneDay, summary), *tools(logs, report, logs.cleaner)]


# ---------- the message ----------


def message(problems: Problems, text: str) -> Message:
    about = Block("The alarm said", items=tuple(Item(says) for says in problems.values()))
    said = "\n".join(f"- {says}" for says in problems.values())
    return Message(
        "What is behind the alarm",
        f"{text}\n\nThe alarm said:\n{said}",
        kind="Explained by AI",
        blocks=(*blocks(text), about),
    )


def excuse(config: Config, state: State, why: str, now: datetime) -> None:
    """Say why there is no explanation, but once a day for each reason: the alarm itself did come."""
    logger.warning(f"no explanation: {why}")
    told = state.setdefault("excuses", {})
    if why in told and now - datetime.fromisoformat(told[why]) < AGAIN:
        return
    results = tell(config, Message("No explanation for the alarm", why, kind="AI", tone="warn"), first_only=True)
    if arrived(results):
        state["excuses"] = {**{k: at for k, at in told.items() if now - datetime.fromisoformat(at) < AGAIN}, why: now.isoformat()}


# ---------- the run ----------


def write(config: Config, rules: ExplainConfig, report: ReportConfig, problems: Problems, now: datetime) -> tuple[str, float]:
    logs = Logs(config, data_dir() / "digest")
    ai = AI.from_choice(report.ai)
    ai.spend_at_most(rules.max_usd)
    answer = ai.write(INSTRUCTIONS, question(config, report, logs, problems, now), look_ups(report, logs))
    return f"{tidy(answer.text, Cleaner(config.clean, config.alike))}\n\n{note(answer.usd)}", answer.usd


def run(config: Config, rules: ExplainConfig, report: ReportConfig, now: datetime) -> bool:
    """Explain what waits, if anything does. False when an explanation was due and did not get out."""
    if not waiting():  # nearly always
        return True
    path = folder() / "state.json"
    state: dict[str, Any] = load_json(path) or {}
    if not (problems := collect(state, now)):
        return True
    before = spent_today(state, now)
    if before + rules.max_usd > rules.max_usd_a_day + 1e-9:
        excuse(config, state, f"The ${rules.max_usd_a_day:.2f} for today is used up. Alarms still come. Explanations go on after 00:00 UTC.", now)
        save_json(path, state)
        return True
    state["usd"] = before + rules.max_usd  # until the real cost is known
    state["explained"] |= dict.fromkeys(problems, now.isoformat())
    save_json(path, state)
    try:
        text, usd = write(config, rules, report, problems, now)
    except AIFailed as exc:
        report_error("the AI explained nothing", exc, context="explain")
        excuse(config, state, f"{exc}.", now)
        save_json(path, state)
        return False
    state["usd"] = before + usd
    save_json(path, state)
    results = tell(config, message(problems, text), first_only=True)
    logger.info(f"explanation sent: {describe(results)}")
    return arrived(results)
