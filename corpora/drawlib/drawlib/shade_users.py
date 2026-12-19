"""Uses a function that shadows its own submodule, by import and by attribute."""
from __future__ import annotations

from . import shade
from .shade import swirl
from .shade.swirl import Twist


def apply(twist: Twist | None = None, fn=shade.swirl, other=swirl) -> float:
    """Call ``shade.swirl`` through the package."""
    return shade.swirl(1.0, twist)
