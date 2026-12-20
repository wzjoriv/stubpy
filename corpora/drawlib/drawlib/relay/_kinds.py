"""A private module: its aliases are written as their values."""
from __future__ import annotations

from typing import Callable, Literal, ParamSpec, TypeVar

T = TypeVar("T")
P = ParamSpec("P")
R = TypeVar("R")

Encoder = Callable[[T], bytes]


def scale(x: float, mode: Literal["up", "down"] = "up") -> float:
    """Scale *x*."""
    return x


def hold(name: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """A decorator factory whose result's type the call's argument solves."""
    def deco(fn: Callable[P, R]) -> Callable[P, R]:
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            return fn(*args, **kwargs)
        return wrapper
    return deco
