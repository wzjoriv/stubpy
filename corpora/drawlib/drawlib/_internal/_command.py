"""A decorator that turns a function into an instance of a class, and a factory annotated with a class."""
from __future__ import annotations

from typing import Any, Callable


class Command:
    """A named command wrapping a callback."""

    def __init__(self, callback: Callable[..., Any]) -> None:
        self.callback = callback

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.callback(*args, **kwargs)


def command(fn):
    """Wrap *fn* in a :class:`Command`; unannotated, so only the runtime value names the type."""
    return Command(fn)


def typed_command(fn: Callable[..., Any]) -> Command:
    """Wrap *fn* in a :class:`Command`, annotated."""
    return Command(fn)


class Grid:
    """A grid of values."""


def constant(*rows: float) -> Grid:
    """A constant grid."""
    return Grid()


def grid():
    """Unannotated: the runtime value's type types the result."""
    return Grid()
