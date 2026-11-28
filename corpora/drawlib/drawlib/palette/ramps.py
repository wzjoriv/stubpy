"""Colour ramps."""
from __future__ import annotations

__all__ = ["ramp"]


def ramp(steps: int) -> list[str]:
    """A grey ramp."""
    return ["#808080"] * steps
