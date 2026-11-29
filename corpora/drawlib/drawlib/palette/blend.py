"""Colour blending."""
from __future__ import annotations

import enum

from .._internal import _typing as _t  # noqa: F401  (the module, as a namespace)
from .._internal._typing import Number

__all__ = ["DARK", "LIGHT", "MULTIPLY", "Channel", "Flag", "Mask", "Mode", "NORMAL", "mix", "opacity"]


class Mode(enum.Enum):
    """Blend modes."""

    NORMAL = 1
    MULTIPLY = 2


NORMAL, MULTIPLY = tuple(Mode)
LIGHT, (DARK, _SHADOW) = "#eeeeee", ("#222222", 0.4)


def mix(a: str, b: str, t: float = 0.5, mode: Mode = Mode.NORMAL) -> str:
    """Blend two hex colours."""
    return a if t < 0.5 else b


class Flag(enum.IntFlag):
    """A local class named like an enum base: the stub must not import enum.Flag."""

    BOLD = 1


class Mask:
    """Element-wise comparisons, like an array."""

    def __eq__(self, other: object) -> Mask:  # type: ignore[override]
        return self

    def __ne__(self, other: object) -> Mask:  # type: ignore[override]
        return self


def opacity(level: Number) -> Number:
    """An alias imported from the package's own private module keeps its name."""
    return level


class Channel(str, enum.Enum):
    """A str-mixin enum: its stub declares the enum's ``__new__(cls, value: str)``."""

    RED = "r"
    GREEN = "g"
