"""A NamedTuple's fields beside a plain mixin's properties: ``Extent(_Corners, Measures)`` derives from both, so its
stub keeps those bases (it was rebuilt as ``Extent(NamedTuple)`` with ``Any`` fields, the mixin and ``_Corners``
dropped); a subclass of an inline ``namedtuple(...)`` call has no base to name and stays a NamedTuple. A
NamedTuple's own body keeps its descriptors and overloads, as any class's does."""
from __future__ import annotations

from collections import namedtuple
from typing import Any, NamedTuple, overload


class Measures:
    @property
    def width(self) -> float:
        return self.right - self.left  # type: ignore[attr-defined]


class _Middle:
    def __get__(self, obj: Any, owner: Any = None) -> float:
        return 0.0


class _Corners(NamedTuple):
    left: float
    right: float

    middle = _Middle()

    @overload
    def shifted(self, by: float) -> _Corners: ...
    @overload
    def shifted(self, by: tuple[float, float]) -> _Corners: ...
    def shifted(self, by: Any) -> _Corners:
        return self


class Extent(_Corners, Measures):
    __slots__ = ()

    def widen(self, by: float) -> Extent:
        return Extent(self.left - by, self.right + by)


class Span(namedtuple("Span", "start stop")):
    def length(self) -> int:
        return self.stop - self.start
