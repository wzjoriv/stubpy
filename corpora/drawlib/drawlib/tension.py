"""Stroke tension settings whose annotation names the stub cannot import, and source spellings worth keeping."""
from __future__ import annotations

import datetime as _dt

globals()["Spline"] = float  # bound at runtime only: no import or definition the stub could write

tension: Spline = 0.5


class Stroke:
    """A stroke whose attribute annotations name a runtime-only binding."""

    smoothing: Spline = 1.0
    drawn: _dt.datetime  # written as the source spells it

    def __init__(self) -> None:
        self.bias: Spline = 0.0
