"""Annotations written as calls (a validator library's ``value: Validated(int)``): no type expression, so the
stub cannot keep the text; ``Annotated`` metadata may hold a call."""
from typing import Annotated


class Range:
    def __init__(self, lo: float, hi: float) -> None:
        self.lo, self.hi = lo, hi


def clip(value: Range(0, 1), scale: float = 1.0) -> float:  # type: ignore[valid-type]
    return scale


def scaled(value: Annotated[float, Range(0, 1)]) -> float:
    return value
