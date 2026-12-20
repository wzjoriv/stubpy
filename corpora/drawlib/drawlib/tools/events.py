"""A record class the module replaces with an accelerated twin when that imports."""
from __future__ import annotations

from typing import NamedTuple

__all__ = ["Event", "parse"]


class Event(NamedTuple):
    kind: str
    x: float
    y: float


def parse(line: str) -> Event:
    kind, x, y = line.split()
    return Event(kind, float(x), float(y))


try:
    from ._events_fast import Event  # type: ignore[assignment]
except ImportError:
    pass
