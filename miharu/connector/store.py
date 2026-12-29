"""Which apps signed in, and their keys, in one JSON file that only the connector can read.

Of a key only a hash is kept, so the file opens nothing for whoever gets hold of it.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from miharu.files import load_json, save_json

MAX_CLIENTS = 300  # anyone can register one, without a password: the oldest unused ones go


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        saved = load_json(path) or {}
        self.clients: dict[str, dict[str, Any]] = saved.get("clients", {})
        self.tokens: dict[str, dict[str, Any]] = saved.get("tokens", {})

    def save(self, now: float) -> None:
        self.tokens = {key: t for key, t in self.tokens.items() if t["expires"] > now}
        used = {t["client"] for t in self.tokens.values()}
        idle = [client for client in self.clients if client not in used]
        for client in idle[: max(0, len(self.clients) - MAX_CLIENTS)]:
            del self.clients[client]
        before = os.umask(0o077)
        try:
            save_json(self.path, {"clients": self.clients, "tokens": self.tokens})
            self.path.chmod(0o600)
        finally:
            os.umask(before)

    def add_token(self, token: str, **about: Any) -> None:  # noqa: ANN401
        self.tokens[digest(token)] = about

    def token(self, token: str, kind: str, now: float) -> dict[str, Any] | None:
        found = self.tokens.get(digest(token))
        return found if found and found["kind"] == kind and found["expires"] > now else None

    def drop(self, token: str) -> None:
        self.tokens.pop(digest(token), None)

    def drop_family(self, family: str) -> None:
        self.tokens = {key: t for key, t in self.tokens.items() if t["family"] != family}
