"""Notifier plug-ins: where alarms, summaries and reports are sent."""

from miharu.notifiers.console import Console
from miharu.notifiers.email import Email

__all__ = ["Console", "Email"]
