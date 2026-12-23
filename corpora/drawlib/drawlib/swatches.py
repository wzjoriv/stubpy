"""Names moved to another module: ``__getattr__`` reads the table only to word its error, so the stub imports none of them."""
from __future__ import annotations

from typing import Final

__all__ = ["Swatch"]

_MOVED: Final = {"Ramp": "drawlib.palette.Colormap", "ramps": "drawlib.palette.colormaps"}


class Swatch:
    """A named colour."""

    name: str


def __getattr__(name: str) -> int:
    if name in _MOVED:
        raise AttributeError(f"drawlib.swatches.{name} is gone; use {_MOVED[name]}", name=name)
    raise AttributeError(name)
