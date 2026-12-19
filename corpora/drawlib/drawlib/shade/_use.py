"""A sibling that imports the shadowed name through the package."""
from __future__ import annotations

from . import swirl
from .swirl import Twist


def run(twist: Twist | None = None, fn=swirl) -> float:
    """Call the package attribute."""
    return swirl(1.0, twist)
