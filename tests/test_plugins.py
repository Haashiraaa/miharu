"""The plug-in base: settings validation, registry by name, abstract methods enforced."""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

import pytest
from pydantic import BaseModel, SecretStr

from miharu.exceptions.errors import ConfigError, PluginDefinitionError, UnknownPlugin
from miharu.plugins import Plugin
from miharu.schemas import PluginChoice


class Widget(Plugin):
    """A throwaway plug-in kind for these tests."""

    kind = "widget"
    registry: ClassVar = {}

    @abstractmethod
    def size(self) -> int: ...


class SpinSettings(BaseModel):
    speed: int = 1
    key: SecretStr = SecretStr("")


class Spinner(Widget):
    name = "spinner"
    settings_model = SpinSettings

    def size(self) -> int:
        return 2


def test_defining_a_plugin_registers_it() -> None:
    assert Widget.get("spinner") is Spinner
    assert Widget.names() == ["spinner"]
    assert Spinner.secret_settings() == {"key"}


def test_unknown_name_lists_the_known_ones() -> None:
    with pytest.raises(UnknownPlugin, match="spinner"):
        Widget.get("nope")


def test_settings_are_validated_with_defaults() -> None:
    assert Spinner().settings == SpinSettings()
    made = Widget.from_choice(PluginChoice(name="spinner", settings={"speed": 5}))
    assert made.settings == SpinSettings(speed=5)


def test_a_wrong_setting_is_named_but_never_shown() -> None:
    with pytest.raises(ConfigError, match="'spinner': speed") as caught:
        Spinner({"speed": "hunter2"})
    assert "hunter2" not in str(caught.value)


def test_abstract_methods_must_be_written() -> None:
    class Half(Widget):
        name = "half"

    with pytest.raises(TypeError):
        Half()  # type: ignore[abstract]
    assert "half" not in Widget.names()


def test_a_name_is_needed_and_can_be_used_once() -> None:
    with pytest.raises(PluginDefinitionError, match="must set"):
        type("Nameless", (Widget,), {"size": lambda self: 1})
    with pytest.raises(PluginDefinitionError, match="two widget"):
        type("Again", (Widget,), {"name": "spinner", "size": lambda self: 1})
