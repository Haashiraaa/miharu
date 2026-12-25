"""Email through any SMTP server."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from miharu.exceptions.errors import SendFailed
from miharu.notifiers.base import Notifier
from miharu.schemas import EmailSettings

TIMEOUT_S = 15
SSL_PORT = 465


class Email(Notifier):
    """Plain-text email. Gmail and Zoho need an app password, not the account's own."""

    name = "email"
    settings_model = EmailSettings
    settings: EmailSettings

    def send(self, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = " ".join(subject.split())
        message["From"] = self.settings.sender or self.settings.user
        message["To"] = self.settings.to
        message.set_content(body)
        try:
            with self.connect() as smtp:
                smtp.login(self.settings.user, self.settings.password.get_secret_value())
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise SendFailed(f"the mail server did not take it ({type(exc).__name__})") from None

    def connect(self) -> smtplib.SMTP:
        host, port = self.settings.host, self.settings.port
        if port == SSL_PORT:
            return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_S, context=ssl.create_default_context())
        smtp = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
        smtp.starttls(context=ssl.create_default_context())
        return smtp
