"""The accelerated event record, imported over the pure one when present."""
from __future__ import annotations

from typing import NamedTuple


class Event(NamedTuple):
    kind: str
    x: float
    y: float
