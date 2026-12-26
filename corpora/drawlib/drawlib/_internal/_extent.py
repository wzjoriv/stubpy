"""An extent tuple whose private class flag and helper other modules read."""
from __future__ import annotations

from typing import NamedTuple


class Extent(NamedTuple):
    low: float
    high: float
    _empty = False

    def _span(self) -> float:
        return self.high - self.low


EMPTY = Extent(0.0, 0.0)
