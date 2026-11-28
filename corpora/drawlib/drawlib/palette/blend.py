"""Colour blending."""
from __future__ import annotations

import enum

__all__ = ["DARK", "LIGHT", "MULTIPLY", "Mode", "NORMAL", "mix"]


class Mode(enum.Enum):
    """Blend modes."""

    NORMAL = 1
    MULTIPLY = 2


NORMAL, MULTIPLY = tuple(Mode)
LIGHT, (DARK, _SHADOW) = "#eeeeee", ("#222222", 0.4)


def mix(a: str, b: str, t: float = 0.5, mode: Mode = Mode.NORMAL) -> str:
    """Blend two hex colours."""
    return a if t < 0.5 else b
