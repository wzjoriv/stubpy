"""Reaches the grid as ``surface.core.PixelGrid``, as PIL's FpxImagePlugin writes ``Image.core.PixelAccess``."""
from __future__ import annotations

from . import surface


def load() -> surface.core.PixelGrid | None:
    return None
