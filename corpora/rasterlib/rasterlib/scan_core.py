"""Binds the compiled ``_scanline`` as ``core``, as PIL's Image binds ``_imaging``."""
from __future__ import annotations

from . import _scanline as core


def make() -> core.Rasterizer:
    return core.Rasterizer()
