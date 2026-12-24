"""Convolution kernels; Cython compiles this ``__init__`` itself, as mypyc compiles a package's."""
from . import box


def radius(size: int) -> int:
    """The half-width of a ``box.width(size)`` kernel."""
    return box.width(size) // 2
