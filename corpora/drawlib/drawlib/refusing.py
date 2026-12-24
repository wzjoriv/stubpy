"""Classes whose metaclass answers an unknown class attribute with ImportError, not AttributeError."""
from __future__ import annotations

from typing import Any


class RefusingType(type):
    """Reading an attribute the class lacks says it is not supported yet."""

    def __getattr__(cls, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        raise ImportError(f"{cls.__name__}.{name} is not supported yet")


class Refusing(metaclass=RefusingType):
    """A class only partly provided."""


class Outline(Refusing):
    def length(self) -> float:
        return 0.0
