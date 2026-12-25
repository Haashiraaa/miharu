"""Shared data types: the settings file, plug-in settings, and what the jobs pass around."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

Problems = dict[str, str]  # a stable key -> one plain sentence
State = dict[str, Any]  # what is remembered between runs, saved as JSON
Summary = dict[str, Any]  # one day, saved as summary.json


@dataclass(frozen=True)
class LogLine:
    at: datetime
    service: str
    message: str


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


Regex = Annotated[str, AfterValidator(_regex)]
Service = Annotated[str, AfterValidator(_service)]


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


class DigestConfig(Strict):
    keep_days: int = Field(default=14, ge=3)  # 3: today and the two days it is compared with
    shown: int = Field(default=8, ge=1)  # kinds of problem listed in the message
    skip: list[Regex] = []  # lines that are counted but not saved


class Config(Strict):
    """miharu.toml. See miharu/scripts/setup/example.toml for what each setting does."""

    name: str
    services: list[Service] = Field(min_length=1)
    plugins: list[str] = []
    source: PluginChoice = PluginChoice(name="journald")
    checks: list[PluginChoice] = [PluginChoice(name="systemd")]
    sections: list[PluginChoice] = []
    notifiers: list[PluginChoice] = []
    clean: list[Replace] = []
    alike: list[Replace] = []
    alarm: AlarmConfig = AlarmConfig()
    digest: DigestConfig = DigestConfig()


# --------------------------------------------------------------------------------------
# Plug-in settings
# --------------------------------------------------------------------------------------
class SystemdSettings(Strict):
    loop_restarts: int = Field(default=3, ge=1)  # this many restarts...
    loop_minutes: int = Field(default=15, ge=1)  # ...in this long is a crash loop


class HttpSettings(Strict):
    url: str = Field(pattern=r"^https?://")
    timeout: float = Field(default=5, gt=0, le=60)


class RequestsSettings(Strict):
    # the first group is the status code; the default fits uvicorn, nginx and Apache lines
    pattern: Regex = r'"[A-Z]+ \S+ HTTP/[\d.]+" (\d{3})\b'


class TelegramSettings(Strict):
    bot_token: SecretStr = Field(min_length=1)
    chat_id: str = Field(min_length=1)


class EmailSettings(Strict):
    """Port 465 uses SSL from the start; any other port (587) uses STARTTLS."""

    host: str = Field(min_length=1)
    port: int = 465
    user: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    sender: str = ""  # empty: the same as user
    to: str = Field(min_length=1)
