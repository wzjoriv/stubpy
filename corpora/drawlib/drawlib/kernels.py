"""Star-imports the kernels, then redefines one of them (numpy's multiarray over _multiarray_umath)."""
from ._internal._kernels import *  # noqa: F403


def blend(a: float, b: float, weight: float = 0.5) -> float:  # redefined: the stub must not star-import it too
    return a * (1 - weight) + b * weight
