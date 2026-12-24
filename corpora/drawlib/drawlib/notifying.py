"""Decorators typed ``(func: F) -> F`` that return a wrapper without ``functools.wraps`` (bokeh's notify_owner)."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, TypeVar, cast

F = TypeVar("F", bound=Callable[..., Any])


def notify(func: F) -> F:
    """Report each call; type checkers see the decorated function unchanged."""
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)
    return cast(F, wrapper)


def logged(func):  # untyped: the wrapper is what a type checker infers
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)
    return wrapper


class Points(list[int]):
    @notify
    def extend_all(self, values: Iterable[int]) -> Points:
        self.extend(values)
        return self


@notify
def total(values: Iterable[int], start: int = 0) -> int:
    return sum(values, start)


@logged
def untyped_total(values: Iterable[int]) -> int:
    return sum(values)
