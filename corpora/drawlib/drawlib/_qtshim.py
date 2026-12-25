"""Binds a class it only imports, as PIL's ImageQt imports ``QPixmap`` from Qt; its stub does not re-export it."""
from __future__ import annotations

from .color import Color as Pixmap

__all__ = ["convert"]


def convert(value: str) -> Pixmap:
    return Pixmap(value)
