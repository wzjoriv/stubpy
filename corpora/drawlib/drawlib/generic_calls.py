"""Instances made by calling a subscripted generic class keep their type arguments, which the run-time type has
lost: ``box = Slot[int]()`` is a ``Slot[int]``, not a bare ``Slot`` (svgwriter's ``half = Half[None]()``)."""
from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class Slot(Generic[T]):
    pass


class Panel:
    box = Slot[int]()
    plain = Slot()


level = Slot[str]()
