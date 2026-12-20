"""Shortcuts typed by a factory whose result has an overloaded ``__call__``: one form joins two nodes."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, ParamSpec, Protocol, TypeVar, overload

P = ParamSpec("P")
R = TypeVar("R")


class Node:
    """A point an edge can join."""


class Edge:
    """A link between two nodes."""

    def __init__(self, source: Node, target: Node, *, bend: float = 0.0) -> None:
        self.source, self.target, self.bend = source, target, bend


class Segment:
    """A straight segment between two points."""

    def __init__(self, x1: float, y1: float, x2: float, y2: float, *, width: float = 1.0) -> None:
        self.points, self.width = (x1, y1, x2, y2), width


if TYPE_CHECKING:
    class _Joining(Protocol[P, R]):
        @overload
        def __call__(self, source: Node, target: Node, /, *, bend: float = 0.0, **kwargs: Any) -> Edge: ...
        @overload
        def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R: ...

    def _joining(cls: Callable[P, R]) -> _Joining[P, R]: ...
else:
    def _joining(cls):
        def shortcut(*args, **kwargs):
            if args and isinstance(args[0], Node):
                return Edge(*args, **kwargs)
            return cls(*args, **kwargs)
        return shortcut


segment = _joining(Segment)


class Sketch:
    """Draws shapes by name."""

    if TYPE_CHECKING:
        segment = _joining(Segment)
    else:
        def segment(self, *args, **kwargs):
            return _joining(Segment)(*args, **kwargs)
