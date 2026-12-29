"""Shared data types: the settings file, plug-in settings, and what the jobs pass around."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, model_validator

Problems = dict[str, str]  # a stable key -> one plain sentence
State = dict[str, Any]  # what is remembered between runs, saved as JSON
Summary = dict[str, Any]  # one day, saved as summary.json


@dataclass(frozen=True)
class LogLine:
    at: datetime
    service: str
    message: str


@dataclass(frozen=True)
class Measure:
    """One number of this moment. What is usual for it is learned (normal.py)."""

    label: str  # names it in messages, and what was learned about it: keep it the same
    value: float
    unit: str = ""
    least: float = 0  # a smaller difference from the usual is never worth a message...
    share: float = 0  # ...nor one smaller than this part of the usual
    tell: Literal["high", "low", "both"] = "high"
    almost: float | None = None  # from here on it is a problem, whatever is usual
    fills: bool = False  # it can only grow to 100, so say when it will get there


@dataclass(frozen=True)
class Tool:
    """One thing the AI may look up. `settings` describes what `run` takes."""

    name: str
    description: str
    settings: type[BaseModel]
    run: Callable[[dict[str, Any]], str]


@dataclass(frozen=True)
class Answer:
    text: str
    usd: float  # what it cost, estimated


# --------------------------------------------------------------------------------------
# What is sent. `body` says all of it as plain text; the rest is for channels that can show more
# --------------------------------------------------------------------------------------
Tone = Literal["plain", "bad", "warn", "good"]


@dataclass(frozen=True)
class Stat:
    value: str
    label: str
    note: str = ""
    tone: Tone = "plain"


@dataclass(frozen=True)
class Item:
    title: str
    text: str = ""
    rows: tuple[tuple[str, str], ...] = ()  # label, value
    log: str = ""  # shown as a piece of a log
    badge: str = ""
    tone: Tone = "plain"


@dataclass(frozen=True)
class Block:
    heading: str = ""
    text: str = ""
    stats: tuple[Stat, ...] = ()
    rows: tuple[tuple[str, str], ...] = ()
    items: tuple[Item, ...] = ()
    tone: Tone = "plain"  # of the heading


@dataclass(frozen=True)
class Message:
    subject: str
    body: str
    kind: str = ""  # such as "Alarm"
    title: str = ""  # empty: the subject
    tone: Tone = "plain"
    blocks: tuple[Block, ...] = ()
    app: str = ""  # filled in when it is sent


# --------------------------------------------------------------------------------------
# Checked text
# --------------------------------------------------------------------------------------
def _regex(value: str) -> str:
    try:
        re.compile(value)
    except re.error as exc:
        raise ValueError(f"not a valid regular expression: {exc}") from None
    return value


def _service(value: str) -> str:
    # these names become arguments of systemctl and journalctl: never let one look like a flag
    if not re.fullmatch(r"[A-Za-z0-9_][\w@.:*?-]*", value):
        raise ValueError("a service name may only hold letters, digits and _ @ . : * ? -")
    return value if value.endswith(".service") else f"{value}.service"


def _container(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_*?][\w.*?-]*", value):
        raise ValueError("a container name may only hold letters, digits and _ . * ? -")
    return value


Regex = Annotated[str, AfterValidator(_regex)]
Service = Annotated[str, AfterValidator(_service)]
Container = Annotated[str, AfterValidator(_container)]
Command = Annotated[list[str], Field(min_length=1)]  # a program and its arguments, no shell


# --------------------------------------------------------------------------------------
# miharu.toml
# --------------------------------------------------------------------------------------
class Strict(BaseModel):
    """A misspelled setting is an error, and an error never prints the value."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class NoSettings(Strict):
    pass


class PluginChoice(Strict):
    """A plug-in picked by name, with its settings."""

    name: str
    settings: dict[str, Any] = {}


class Replace(Strict):
    pattern: Regex
    replace: str


class AlarmConfig(Strict):
    confirm: int = Field(default=3, ge=1)  # runs in a row before a problem is told
    remind_hours: float = Field(default=6, gt=0)


class WatchConfig(Strict):
    """New errors, and far more of them than usual, told within minutes (watch.py)."""

    warnings: bool = False  # tell about warnings as well as errors
    wait_minutes: int = Field(default=15, ge=0)  # between two messages; what comes up is kept
    jump: float = Field(default=3, gt=1)  # an hour with this many times a usual DAY's number...
    at_least: int = Field(default=20, ge=2)  # ...and this many is far more than usual


class ReleasesConfig(Strict):
    """Says which release a problem came after (releases.py)."""

    version: Command  # prints the version that is on the server
    hours: float = Field(default=6, gt=0)  # a problem that begins later is not linked


class NormalConfig(Strict):
    """Learns what is usual for the server's numbers, and tells when one is not (normal.py)."""

    minutes: int = Field(default=10, ge=3)  # looks back this far: most of it has to be unusual
    full_in_days: float = Field(default=3, gt=0)  # tell when a disk will be full this soon


class DigestConfig(Strict):
    keep_days: int = Field(default=14, ge=3)  # 3: today and the two days it is compared with
    shown: int = Field(default=8, ge=1)  # kinds of problem listed in the message
    skip: list[Regex] = []  # lines that are counted but not saved


class DailyTestsConfig(Strict):
    # a name is also the name of a file in <data>/tests/
    commands: dict[Annotated[str, Field(pattern=r"^[\w-]+$")], Command] = Field(min_length=1)
    minutes: int = Field(default=15, ge=1)  # a test that takes longer has failed


class ReportConfig(Strict):
    ai: PluginChoice
    about: str = ""  # what the app is, in the owner's words
    commands: dict[str, Command] = {}
    code_dir: Path | None = None  # a git folder the AI may read


class ExplainConfig(Strict):
    """The AI looks into a new problem straight away (explain.py). Uses what [report] says."""

    max_usd: float = Field(default=0.20, gt=0)  # for one explanation
    max_usd_a_day: float = Field(default=0.60, gt=0)  # for all of them, from 00:00 UTC

    @model_validator(mode="after")
    def _one_fits_in_a_day(self) -> Self:
        if self.max_usd > self.max_usd_a_day:
            raise ValueError("max_usd is for one explanation, so it can't be more than max_usd_a_day")
        return self


class ConnectorConfig(Strict):
    """Lets Claude read the cleaned logs when its owner asks (miharu/connector/)."""

    # where the internet finds it; plain http only for trying it out on one computer
    url: str = Field(pattern=r"^(https://[\w.-]+(:\d+)?|http://(localhost|127\.0\.0\.1):\d+)$")
    port: int = Field(default=8790, ge=1024, le=65535)  # on this server only, behind your web server
    redirects: list[str] = []  # sign-in return addresses of other AI apps than Claude


class Config(Strict):
    """miharu.toml. See miharu/scripts/setup/example.toml for what each setting does."""

    name: str
    services: list[Service] = []  # of systemd
    containers: list[Container] = []  # of Docker
    plugins: list[str] = []
    source: PluginChoice = PluginChoice(name="journald")
    checks: list[PluginChoice] = [PluginChoice(name="systemd")]
    sections: list[PluginChoice] = []
    notifiers: list[PluginChoice] = []
    clean: list[Replace] = []
    alike: list[Replace] = []
    alarm: AlarmConfig = AlarmConfig()
    watch: WatchConfig | None = None  # none unless [watch] is there
    releases: ReleasesConfig | None = None  # none unless this is filled in
    normal: NormalConfig | None = None  # none unless [normal] is there
    meters: list[PluginChoice] = []  # your own numbers, beside the built-in ones
    digest: DigestConfig = DigestConfig()
    tests: DailyTestsConfig | None = None  # none unless this is filled in
    report: ReportConfig | None = None  # no AI unless this is filled in
    explain: ExplainConfig | None = None  # none unless [explain] is there
    connector: ConnectorConfig | None = None  # no connector unless this is filled in

    @model_validator(mode="after")
    def _watches_something(self) -> Self:
        if not self.services and not self.containers:
            raise ValueError("say what to watch: fill in services, containers or both")
        return self

    @model_validator(mode="after")
    def _explain_needs_an_ai(self) -> Self:
        if self.explain and not self.report:
            raise ValueError("[explain] uses the AI of [report]: fill that in too")
        return self


# --------------------------------------------------------------------------------------
# Plug-in settings
# --------------------------------------------------------------------------------------
class SystemdSettings(Strict):
    loop_restarts: int = Field(default=3, ge=1)  # this many restarts...
    loop_minutes: int = Field(default=15, ge=1)  # ...in this long is a crash loop


class HttpSettings(Strict):
    url: str = Field(pattern=r"^https?://")
    timeout: float = Field(default=5, gt=0, le=60)


class CommandMeterSettings(Strict):
    label: str = Field(min_length=1)  # what to call the number
    command: Command  # prints one number
    unit: str = ""
    tell: Literal["high", "low", "both"] = "both"
    least: float = Field(default=0, ge=0)  # a smaller difference is not worth a message
    timeout: float = Field(default=10, gt=0, le=30)


class RequestsSettings(Strict):
    # the first group is the status code; the default fits uvicorn, nginx and Apache lines
    pattern: Regex = r'"[A-Z]+ \S+ HTTP/[\d.]+" (\d{3})\b'


class CountsSettings(Strict):
    lines: dict[str, Regex] = Field(min_length=1)  # what to call it -> the lines to count
    jump: float = Field(default=3, gt=1)  # this many times the usual number is a jump...
    at_least: int = Field(default=5, ge=1)  # ...from this many on


class ErrorsSettings(Strict):
    files: list[Path] = Field(min_length=1)  # each an errors_log.jsonl


class EmailSettings(Strict):
    """Port 465 uses SSL from the start; any other port (587) uses STARTTLS."""

    host: str = Field(min_length=1)
    port: int = 465
    user: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    sender: str = ""  # empty: the same as user
    to: str = Field(min_length=1)


class ClaudeSettings(Strict):
    api_key: SecretStr = Field(min_length=1)
    model: str = "claude-sonnet-5-6"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    max_usd: float = Field(default=0.5, gt=0)  # for one report
    max_turns: int = Field(default=20, ge=1)
    max_output: int = Field(default=8000, ge=2000)  # tokens for one answer, thinking included
    price_in: float = Field(default=2, gt=0)  # dollars for a million tokens, for max_usd
    price_out: float = Field(default=10, gt=0)


# --------------------------------------------------------------------------------------
# What the AI gives each look-up (lookup.py)
# --------------------------------------------------------------------------------------
class SearchLog(Strict):
    day: date
    text: str = Field(min_length=2)
    service: str = ""


class ReadLog(Strict):
    day: date
    start: str = Field(pattern=r"^\d\d:\d\d$")
    end: str = Field(pattern=r"^\d\d:\d\d$")
    service: str = ""


class OneDay(Strict):
    day: date


class RunCommand(Strict):
    name: str


class SearchCode(Strict):
    text: str = Field(min_length=3)


class ReadCode(Strict):
    file: str
    line: int = Field(default=1, ge=1)
