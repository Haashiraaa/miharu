"""The data folder: where state and the daily summaries are."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from haashi.utility import FileHandler

from miharu.config.settings import get_settings


def data_dir() -> Path:
    """Made on first use, closed to other users: even a cleaned log is not for everyone."""
    folder = get_settings().data_dir.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True, mode=0o750)
    return folder


def load_json(path: Path) -> dict[str, Any] | None:
    """None when the file is missing or damaged."""
    try:
        found = FileHandler().read_json(path)
    except Exception:
        return None
    return found if isinstance(found, dict) else None


def save_json(path: Path, value: dict[str, Any]) -> None:
    FileHandler().save_json(value, path, indent=1)  # atomic: never half a file
