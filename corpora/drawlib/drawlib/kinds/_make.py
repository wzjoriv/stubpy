"""Classes renamed into the package that re-exports them, and a partial object, which has no home of its own."""
import functools


class Dot:
    radius: float = 1.0


Dot.__module__ = "drawlib.kinds"


def _mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


halfway = functools.partial(_mix, t=0.5)
