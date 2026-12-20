"""A helper whose signature another module's call value copies."""
from __future__ import annotations

from typing import Literal


def parse(value: str, mode: Literal["fast", "exact"] | None = None) -> float:
    return float(value)
