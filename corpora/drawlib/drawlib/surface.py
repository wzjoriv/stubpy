"""Binds ``_pixels`` as ``core``; its stub does not re-export it (``as core``, not ``as _pixels``)."""
from __future__ import annotations

from . import _pixels as core


def grid() -> core.PixelGrid:
    return core.PixelGrid()
