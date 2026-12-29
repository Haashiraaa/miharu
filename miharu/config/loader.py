"""Reads miharu.toml, fills in the secrets it points at, and imports your own plug-ins."""

from __future__ import annotations

import importlib
import os
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from pydantic import ValidationError

from miharu.config.settings import get_settings
from miharu.exceptions.errors import ConfigError
from miharu.plugins import explain
from miharu.schemas import Config

ENV = "env:"  # password = "env:SMTP_PASSWORD"


def environment(folder: Path) -> dict[str, str | None]:
    """The .env beside miharu.toml, with real environment variables winning."""
    return {**dotenv_values(folder / ".env"), **os.environ}


def fill_in(value: Any, env: Mapping[str, str | None]) -> Any:  # noqa: ANN401
    """The same settings with every "env:NAME" replaced by that variable."""
    if isinstance(value, dict):
        return {k: fill_in(v, env) for k, v in value.items()}
    if isinstance(value, list):
        return [fill_in(v, env) for v in value]
    if not isinstance(value, str) or not value.startswith(ENV):
        return value
    name = value.removeprefix(ENV)
    if not (found := env.get(name)):
        raise ConfigError(f"miharu.toml uses {value}, but {name} is not set (see .env.example)")
    return found


def import_plugins(modules: list[str], folder: Path) -> None:
    """Import each module, which registers its plug-ins. One may sit beside miharu.toml."""
    if modules and str(folder) not in sys.path:
        sys.path.append(str(folder))  # last, so a file there can't replace a real package
    for module in modules:
        try:
            importlib.import_module(module)
        except ImportError as exc:
            raise ConfigError(f"plug-in module {module!r} could not be imported: {exc}") from exc


def config_path() -> Path:
    return get_settings().config.expanduser().resolve()


def read_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise ConfigError(f"{path} could not be read. Make one: miharu setup config") from None
    except ValueError as exc:
        raise ConfigError(f"{path} is not valid TOML: {exc}") from None


def load_config(path: Path | None = None) -> Config:
    path = (path or get_settings().config).expanduser().resolve()
    raw = read_toml(path)
    try:
        config = Config.model_validate(fill_in(raw, environment(path.parent)))
    except ValidationError as exc:
        raise ConfigError(f"{path.name}: {explain(exc)}") from None
    import_plugins(config.plugins, path.parent)
    return config


READING = ("name", "services", "containers", "source", "digest", "clean", "alike", "connector")


def load_reading_config() -> Config:
    """Only what reading the logs takes. The connector runs as a user who can't open .env, so no
    secret is filled in, and none of your own plug-ins is imported: they may need one."""
    path = config_path()
    raw = read_toml(path)
    try:
        return Config.model_validate({key: raw[key] for key in READING if key in raw})
    except ValidationError as exc:
        raise ConfigError(f"{path.name}: {explain(exc)}") from None
