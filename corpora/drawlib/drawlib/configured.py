"""Class-level settings a subclass overrides without an annotation: a base declaring ``ClassVar`` under a
metaclass that drops class annotations and copies the setting onto every subclass (as pydantic's
``model_config``); the stub of a subclass that only inherits the setting does not repeat it."""
from __future__ import annotations

from typing import Any, ClassVar


class _ModelMeta(type):
    def __new__(mcs, name: str, bases: tuple[type, ...], namespace: dict[str, Any]) -> _ModelMeta:
        cls = super().__new__(mcs, name, bases, namespace)
        cls.__annotations__ = {}
        merged: dict[str, object] = {}
        for base in reversed(cls.__mro__[1:]):
            merged.update(base.__dict__.get("config", {}))
        merged.update(namespace.get("config", {}))
        cls.config = merged
        return cls


class Model(metaclass=_ModelMeta):
    config: ClassVar[dict[str, object]] = {}


class Open(Model):
    config = {"extra": "allow"}


class Contact(Open):
    name: str | None = None
