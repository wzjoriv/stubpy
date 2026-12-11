"""A class defined in a private module and exposed by its public parent package (``drawlib.palette``)."""
from __future__ import annotations


class Spectrum:
    """A linear blend between two colours."""

    def __init__(self, start: str, stop: str) -> None:
        self.start = start
        self.stop = stop
