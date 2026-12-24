"""Box kernels, a plain submodule of the compiled ``kernels`` package."""


def width(size: int) -> int:
    """The odd kernel width that covers ``size`` pixels on each side."""
    return 2 * size + 1
