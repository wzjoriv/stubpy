"""A class left out of ``__all__`` that a sibling reaches as ``ticks.Tick``."""
import time

__all__ = ["now"]


def now() -> float:
    return time.monotonic()


class Tick:
    def __init__(self) -> None:
        self.at = now()
