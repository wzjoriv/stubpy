"""Decorators that turn a function into an instance of a class, plain or made by a factory, and factories annotated
with a class."""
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


class Group(Command):
    """A command holding subcommands."""


def group(name: str) -> Callable[[Callable[..., Any]], Group]:
    """A decorator making a :class:`Group` called *name*."""
    return Group


def loose_group(name: str):
    """Unannotated: only the runtime value names the :class:`Group` it makes."""
    return Group


def option(flag: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """A decorator returning the function it is given."""
    return lambda fn: fn


def passes_context(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Return *fn* unchanged."""
    return fn


def as_group(fn: Callable[..., Any]) -> Group:
    """Wrap *fn* in a :class:`Group`, annotated with the class itself."""
    return Group(fn)


def titled(name: str) -> Group:
    """Annotated with :class:`Group`, not a decorator type, though it returns one."""
    return as_group
