"""Kernels without ``__all__``: a star import of this module binds every public name."""


def blend(a: float, b: float) -> float:
    return (a + b) / 2


def scale(a: float, k: float) -> float:
    return a * k
