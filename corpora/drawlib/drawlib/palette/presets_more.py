"""Preset assignments over a descriptor generic in a ParamSpec and a return type (svgwriter's typed views)."""
from __future__ import annotations

import typing
from collections.abc import Callable
from typing import Any, Generic, ParamSpec, TypeVar, overload

__all__ = ["Ring", "Shapes", "Star", "ring", "star"]

_P = ParamSpec("_P")
_R = TypeVar("_R")


class Star:
    @overload
    def __init__(self, points: int) -> None: ...
    @overload
    def __init__(self, center: tuple[float, float], r: float) -> None: ...
    def __init__(self, *args: Any) -> None:
        self.args = args


class Ring:
    def __init__(self, r: float, *, width: float = 1.0) -> None:
        self.r = r


@overload
def star(points: int) -> Star: ...
@overload
def star(center: tuple[float, float], r: float) -> Star: ...
def star(*args: Any) -> Star:
    return Star(*args)


def ring(r: float, *, width: float = 1.0) -> Ring:
    return Ring(r, width=width)


class _View(Generic[_P, _R]):
    def __init__(self, fn: Callable[_P, _R]) -> None:
        self.fn = fn

    def __get__(self, obj: object, owner: type | None = None) -> Callable[_P, _R]:
        return self.fn


def _view(fn: Callable[_P, _R]) -> _View[_P, _R]:
    return _View(fn)


class Shapes:
    """``doc.paths.<shape>``: each view takes the target's parameters and returns what it returns."""

    circle = _view(ring)

    if typing.TYPE_CHECKING:
        ring_at = _view(ring)
        star_at = _view(star)
        new_star = _view(Star)
        new_ring = _view(Ring)
        build = staticmethod(star)
        build_ring = staticmethod(ring)
