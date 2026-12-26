"""Class-level settings a subclass overrides without an annotation: a base declaring ``ClassVar`` under a
metaclass that drops class annotations and copies the setting onto every subclass (as pydantic's
``model_config``) and a staticmethod the base declares as a ``ClassVar`` callable (as pydantic v1's
``__json_encoder__``); the stub of a subclass that only inherits them does not repeat them."""
from __future__ import annotations

from typing import Any, Callable, ClassVar


def _encode(obj: Any) -> Any:
    return obj


class _ModelMeta(type):
    def __new__(mcs, name: str, bases: tuple[type, ...], namespace: dict[str, Any]) -> _ModelMeta:
        cls = super().__new__(mcs, name, bases, namespace)
        cls.__annotations__ = {}
        merged: dict[str, object] = {}
        for base in reversed(cls.__mro__[1:]):
            merged.update(base.__dict__.get("config", {}))
        merged.update(namespace.get("config", {}))
        cls.config = merged
        cls.encoder = staticmethod(_encode)
        return cls


class Model(metaclass=_ModelMeta):
    config: ClassVar[dict[str, object]] = {}
    encoder: ClassVar[Callable[[Any], Any]] = lambda x: x


class Open(Model):
    config = {"extra": "allow"}


class Contact(Open):
    name: str | None = None
