"""Reaches the compiled class as ``scan_core.core.Rasterizer`` (PIL's ``Image.core.PixelAccess``)."""
from __future__ import annotations

from . import scan_core


def job() -> scan_core.core.Rasterizer | None:
    return None
