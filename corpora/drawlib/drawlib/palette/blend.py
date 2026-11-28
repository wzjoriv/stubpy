"""Colour blending."""
from __future__ import annotations

__all__ = ["mix"]


def mix(a: str, b: str, t: float = 0.5) -> str:
    """Blend two hex colours."""
    return a if t < 0.5 else b
