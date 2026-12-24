"""Definitions registered again under a version branch by applying a decorator to the name (numba's mathdecl)."""
from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")

REGISTERED: list[tuple[str, object]] = []


def register(key: str) -> Callable[[T], T]:
    """Record *key* for the decorated object and return it unchanged."""
    def wrap(obj: T) -> T:
        REGISTERED.append((key, obj))
        return obj
    return wrap


@register("unary")
class Unary:
    cases: list[str] = []


def scale(value: float) -> float:
    return value * 2.0


if sys.version_info >= (3, 11):
    Unary = register("exp2")(Unary)
    scale = register("scale")(scale)
