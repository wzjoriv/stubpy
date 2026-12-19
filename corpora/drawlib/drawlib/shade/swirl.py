"""Defines ``swirl``, which the package ``__init__`` re-exports over the module."""
from __future__ import annotations


class Twist:
    """A twist angle."""

    def __init__(self, turns: float = 1.0) -> None:
        self.turns = turns


def swirl(amount: float = 1.0, twist: Twist | None = None) -> float:
    """Return *amount* scaled by *twist*."""
    return amount * (twist.turns if twist else 1.0)
