"""Functions that claim the package root as their module (numpy sets ``__module__ = "numpy"`` on ufuncs)."""


def hypot(a: float, b: float) -> float:
    return (a * a + b * b) ** 0.5


hypot.__module__ = "drawlib"
