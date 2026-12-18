"""Descriptor attributes, and methods a factory call makes in the class body."""
from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any, Generic, TypeVar, overload

from .attributes.length import Length

__all__ = ["Gauge", "Knob", "LengthAttr", "LooseSlot", "Slot", "SpanAttr", "WidthAttr"]

T = TypeVar("T")


class LengthAttr:
    """A length read as :class:`Length` and set from a length or a number."""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = "_" + name

    def __get__(self, obj, objtype=None) -> Length:
        return getattr(obj, self.name, Length(0))

    def __set__(self, obj, value: Length | float) -> None:
        setattr(obj, self.name, Length.parse(value))


class WidthAttr:
    """A length read and set as :class:`Length`."""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = "_" + name

    def __get__(self, obj, objtype=None) -> Length:
        return getattr(obj, self.name, Length(0))

    def __set__(self, obj, value: Length) -> None:
        setattr(obj, self.name, value)


class SpanAttr:
    """A read-only length."""

    def __get__(self, obj, objtype=None) -> Length:
        return Length(1)


class Slot(Generic[T]):
    """A value read and set as ``T``; the class itself on class access."""

    def __init__(self, default: T) -> None:
        self.default = default

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = "_" + name

    @overload
    def __get__(self, obj: None, objtype: type | None = None) -> Slot[T]: ...
    @overload
    def __get__(self, obj: object, objtype: type | None = None) -> T: ...
    def __get__(self, obj: object | None, objtype: type | None = None) -> Slot[T] | T:
        return self if obj is None else getattr(obj, self.name, self.default)

    def __set__(self, obj: object, value: T) -> None:
        setattr(obj, self.name, value)


class LooseSlot(Generic[T]):
    """A value read as ``T`` and set from ``T`` or its text."""

    def __get__(self, obj: object, objtype: type | None = None) -> T:
        return obj._loose  # type: ignore[attr-defined]

    def __set__(self, obj: object, value: T | str) -> None:
        obj._loose = value  # type: ignore[attr-defined]


class Knob:
    """A setting of a :class:`Gauge`."""

    def __init__(self, gauge: Gauge) -> None:
        self.gauge = gauge


def _factory(kind: type[Knob]) -> Callable[[Gauge], Knob]:
    def make(self: Gauge) -> Knob:
        """Add a knob to the gauge and return it."""
        return kind(self)

    return make


class _Maker:
    """Builds, on access, a method that makes one *kind* for the instance."""

    def __init__(self, kind: type[Knob]) -> None:
        self.kind = kind

    def __get__(self, obj, objtype=None):
        kind = self.kind

        @functools.wraps(kind)
        def made(this: Any) -> Knob:
            return kind(this)

        made.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
            [inspect.Parameter("this", inspect.Parameter.POSITIONAL_ONLY)], return_annotation=kind)
        return made if obj is None else made.__get__(obj, objtype)


class Gauge:
    """Every descriptor shape, and a method a factory call makes."""

    cx = LengthAttr()
    width = WidthAttr()
    span = SpanAttr()
    level = Slot[Length](Length(0))
    ratio = Slot(1.5)
    mark = LooseSlot[Length]()
    knob = _factory(Knob)
    dial = _Maker(Knob)
