"""Where things are, from MIHARU_* environment variables or .env in the folder you run from."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read once per process. What to watch is in miharu.toml instead (loader.py)."""

    model_config = SettingsConfigDict(env_prefix="MIHARU_", env_file=".env", extra="ignore")

    config: Path = Path("miharu.toml")
    data_dir: Path = Path("data")  # cleaned logs, summaries, state and the error log
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    log_json: bool = False  # one JSON object per line, for log collectors
    # opened after every good run of the alarm, so that silence means trouble (heartbeat.py). Not in
    # miharu.toml, where a secret that is not set yet would stop every job
    heartbeat_url: SecretStr = SecretStr("")
    # set by systemd for the connector, whose user can write nowhere else
    state_dir: Path | None = Field(default=None, validation_alias="STATE_DIRECTORY")


@lru_cache
def get_settings() -> Settings:
    return Settings()
