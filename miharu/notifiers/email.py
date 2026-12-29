"""Email through any SMTP server."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from miharu.exceptions.errors import SendFailed
from miharu.notifiers import layout
from miharu.notifiers.base import Notifier
from miharu.schemas import EmailSettings, Message

TIMEOUT_S = 15
SSL_PORT = 465


class Email(Notifier):
    """Email with a layout, and the same as plain text for programs that show no HTML.
    and Zoho need an app password, not the account's own."""

    name = "email"
    settings_model = EmailSettings
    settings: EmailSettings

    def send(self, subject: str, body: str) -> None:
        self.deliver(Message(subject, body))

    def letter(self, message: Message) -> EmailMessage:
        letter = EmailMessage()
        letter["Subject"] = " ".join(message.subject.split())
        letter["From"] = self.settings.sender or self.settings.user
        letter["To"] = self.settings.to
        letter.set_content(message.body)
        letter.add_alternative(layout.page(message), subtype="html")
        html = letter.get_payload()[1]  # type: ignore[index]
        logo = layout.LOGO.read_bytes()
        html.add_related(logo, "image", "png", cid=f"<{layout.LOGO_ID}>", disposition="inline")  # type: ignore[union-attr]
        return letter

    def deliver(self, message: Message) -> None:
        letter = self.letter(message)
        try:
            with self.connect() as smtp:
                smtp.login(self.settings.user, self.settings.password.get_secret_value())
                smtp.send_message(letter)
        except (OSError, smtplib.SMTPException) as exc:
            raise SendFailed(f"the mail server did not take it ({type(exc).__name__})") from None

    def connect(self) -> smtplib.SMTP:
        host, port = self.settings.host, self.settings.port
        if port == SSL_PORT:
            return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_S, context=ssl.create_default_context())
        smtp = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
        smtp.starttls(context=ssl.create_default_context())
        return smtp
