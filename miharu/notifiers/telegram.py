"""Telegram bot messages."""

from __future__ import annotations

import requests

from miharu.exceptions.errors import SendFailed
from miharu.notifiers.base import Notifier
from miharu.schemas import TelegramSettings

API_URL = "https://api.telegram.org"
TIMEOUT_S = 15
MAX_CHARS = 4000  # Telegram refuses a message over 4096 characters


class Telegram(Notifier):
    """Posts to one chat through a bot. One try: the alarm runs again in a minute, and the
    summary goes on to the next channel."""

    name = "telegram"
    settings_model = TelegramSettings
    settings: TelegramSettings

    def send(self, subject: str, body: str) -> None:
        text = f"{subject}\n\n{body}"
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS] + "\n(cut)"
        url = f"{API_URL}/bot{self.settings.bot_token.get_secret_value()}/sendMessage"
        try:
            r = requests.post(
                url, json={"chat_id": self.settings.chat_id, "text": text}, timeout=TIMEOUT_S
            )
        except requests.RequestException as exc:
            # only the type, and no `from exc`: the message holds the address with the token
            raise SendFailed(f"Telegram could not be reached ({type(exc).__name__})") from None
        if r.status_code != 200:
            raise SendFailed(f"Telegram answered {r.status_code}: {r.text[:200]}")
