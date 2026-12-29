"""The one password of the connector. miharu makes it, shows it once and saves only its hash."""

from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

from miharu.files import load_json, save_json

LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # none that look alike
GROUPS, SIZE = 5, 5  # about 120 bits: guessing it is hopeless


def hashed(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


class Password:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "password.json"

    def exists(self) -> bool:
        return load_json(self.path) is not None

    def make(self) -> str:
        """A new password. Everything that signed in with the one before is signed out."""
        word = "-".join("".join(secrets.choice(LETTERS) for _ in range(SIZE)) for _ in range(GROUPS))
        salt = secrets.token_bytes(16)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        save_json(self.path, {"salt": salt.hex(), "hash": hashed(word, salt)})
        return word

    def matches(self, given: str) -> bool:
        saved = load_json(self.path)
        if saved is None or len(given) > 200:
            return False
        return secrets.compare_digest(hashed(given.strip().lower(), bytes.fromhex(saved["salt"])), saved["hash"])

    def mark(self) -> str:
        """Changes when the password does. Not the hash itself, only something made from it."""
        saved = load_json(self.path) or {}
        return hashlib.sha256(f"mark {saved.get('hash')}".encode()).hexdigest()[:16]
