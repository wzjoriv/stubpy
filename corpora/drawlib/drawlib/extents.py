"""Reads Extent's private members: the flag is no stub field, the helper stays."""
from __future__ import annotations

from drawlib._internal._extent import Extent


def width(extent: Extent) -> float:
    return 0.0 if extent._empty else extent._span()
