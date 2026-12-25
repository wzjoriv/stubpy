"""Stores an instance of a class its sibling ``ticks`` leaves out of ``__all__``."""
from . import ticks


class Meter:
    def __init__(self) -> None:
        self.start = ticks.Tick()
