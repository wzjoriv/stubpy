"""Typed decorators for :mod:`drawlib.pen`."""
from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Concatenate, TypeVar

from drawlib._internal._typing import P, R

S = TypeVar("S")


def chainable(f: Callable[Concatenate[S, P], object]) -> Callable[Concatenate[S, P], S]:
    @functools.wraps(f)
    def wrapper(self: S, *args: P.args, **kwargs: P.kwargs) -> S:
        f(self, *args, **kwargs)
        return self
    return wrapper


def counted(f: Callable[P, object]) -> Callable[P, int]:
    @functools.wraps(f)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        f(*args, **kwargs)
        return 1
    return wrapper


def logged(f: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(f)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return f(*args, **kwargs)
    return wrapper


def keyed(f: Callable[P, R]) -> Callable[[str], R]:
    return lambda key: f()  # type: ignore[call-arg]


def listed(f: Callable[P, R]) -> Callable[P, list[R]]:
    return lambda *args, **kwargs: [f(*args, **kwargs)]
