"""The base every plug-in kind builds on: settings, and a registry of plug-ins by name.

Each kind (Source, Check, Section, Notifier) is an abstract subclass of Plugin with its own
`registry`. A concrete plug-in sets `name` (and `settings_model` if it has settings); defining
the class registers it, so miharu.toml can refer to it by name. Your own plug-ins are ordinary
Python modules listed under `plugins` in miharu.toml: importing them is what registers them.
"""

from __future__ import annotations

import inspect
from abc import ABC
from collections.abc import Mapping
from typing import Any, ClassVar, Self

from pydantic import BaseModel, SecretStr, ValidationError

from miharu.exceptions.errors import ConfigError, PluginDefinitionError, UnknownPlugin
from miharu.schemas import NoSettings, PluginChoice


def explain(exc: ValidationError) -> str:
    """What is wrong with the settings, by name, without the values: one can be a secret."""
    errors = exc.errors(include_input=False, include_context=False, include_url=False)
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in errors)


class Plugin(ABC):
    """Base of every plug-in kind."""

    kind: ClassVar[str] = "plugin"
    name: ClassVar[str]
    settings_model: ClassVar[type[BaseModel]] = NoSettings
    registry: ClassVar[dict[str, type[Plugin]]] = {}

    def __init__(self, settings: BaseModel | Mapping[str, Any] | None = None) -> None:
        try:
            self.settings = self.settings_model.model_validate(settings or {})
        except ValidationError as exc:
            raise ConfigError(f"{self.kind} {self.name!r}: {explain(exc)}") from None

    def __init_subclass__(cls, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init_subclass__(**kwargs)
        if inspect.isabstract(cls):
            return
        name = cls.__dict__.get("name")
        if not name:
            raise PluginDefinitionError(f"{cls.__name__} must set a `name` to be registered")
        if name in cls.registry:
            raise PluginDefinitionError(f"two {cls.kind} plug-ins are named {name!r}")
        cls.registry[name] = cls

    @classmethod
    def get(cls, name: str) -> type[Self]:
        """The registered plug-in class of this kind with that name."""
        try:
            return cls.registry[name]  # type: ignore[return-value]
        except KeyError:
            known = ", ".join(sorted(cls.registry)) or "none"
            raise UnknownPlugin(f"no {cls.kind} plug-in named {name!r} (known: {known})") from None

    @classmethod
    def names(cls) -> list[str]:
        return sorted(cls.registry)

    @classmethod
    def secret_settings(cls) -> set[str]:
        """Settings typed SecretStr (bot tokens and the like): never shown."""
        fields = cls.settings_model.model_fields
        return {name for name, f in fields.items() if f.annotation is SecretStr}

    @classmethod
    def from_choice(cls, choice: PluginChoice) -> Self:
        """A ready plug-in of this kind, from a name and settings in miharu.toml."""
        return cls.get(choice.name)(choice.settings)
