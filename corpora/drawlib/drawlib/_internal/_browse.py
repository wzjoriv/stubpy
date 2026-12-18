"""Accessors a module unpacks from one call, typed only by the factory's return annotation."""
from __future__ import annotations

from typing import Callable


class Item:
    """One catalogue entry."""


def views(table) -> tuple[Callable[[], list], Callable[[str], Item], Callable[[], dict]]:
    """The ``list``, ``get`` and ``swatches`` accessors of *table*."""
    return lambda: sorted(table), table.__getitem__, lambda: dict(table)


def sizes() -> tuple[int, ...]:
    """Any number of sizes."""
    return 1, 2, 3


def pair():
    """No annotation: the unpacked names stay untyped."""
    return 1, 2


def mismatched() -> tuple[int, int, int]:
    """An annotation with more elements than the call site unpacks."""
    return 1, 2  # type: ignore[return-value]
