"""A private alias kept in ``__all__`` for old callers, bound from a call."""
from __future__ import annotations

from .frames import renamed

__all__ = ["cut_mask", "_cut_mask"]


def cut_mask(shape: str) -> str:
    return shape.strip()


_cut_mask = renamed("_cut_mask", "cut_mask", cut_mask)
