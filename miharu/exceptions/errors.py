"""Every custom error in miharu. Catch MiharuError to catch them all.

Each one also subclasses the built-in error it replaces, so `except KeyError` and the like
keep working.
"""

from __future__ import annotations


class MiharuError(Exception):
    """Base of every miharu error."""


# --------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------
class ConfigError(MiharuError, ValueError):
    """miharu.toml, or a variable it points at, is missing or wrong. Its message names the
    setting but never its value, which can be a secret."""


# --------------------------------------------------------------------------------------
# Plug-ins
# --------------------------------------------------------------------------------------
class PluginError(MiharuError):
    """A plug-in is defined or picked wrongly."""


class PluginDefinitionError(PluginError, TypeError):
    """A plug-in class has no name, or its name is already taken in its kind."""


class UnknownPlugin(PluginError, KeyError):
    """No plug-in of that kind is registered under that name."""

    def __str__(self) -> str:  # KeyError would wrap the message in quotes
        return str(self.args[0]) if self.args else ""


# --------------------------------------------------------------------------------------
# Reading logs and sending messages
# --------------------------------------------------------------------------------------
class SourceError(MiharuError, RuntimeError):
    """The logs could not be read."""


class SendFailed(MiharuError, RuntimeError):
    """A channel did not take the message. Its message never includes a token or password."""


class AIFailed(MiharuError, RuntimeError):
    """The AI wrote no report. Its message never includes a key or what was sent."""
