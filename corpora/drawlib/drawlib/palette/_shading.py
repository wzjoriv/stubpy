"""Shade functions that type checkers alone see as preset methods (``blend._ShadeNames``)."""
from __future__ import annotations


def lighten(colour: str, amount: float = 0.1, *, clamp: bool = True) -> str:
    return colour


def pulse(colour: str, t: float, depth: float = 0.5) -> str:
    return colour
