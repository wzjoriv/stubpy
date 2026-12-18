"""TypeVar and NewType arguments naming a private, untyped name the stub leaves out, bound by a call."""
from __future__ import annotations

from typing import NewType, TypeVar

from .color import Color


def _pick() -> type[Color]:
    return Color


_Base = _pick()

PaintT = TypeVar("PaintT", bound=_Base)  # type: ignore[valid-type]
Swatch = NewType("Swatch", _Base)  # type: ignore[valid-type]
