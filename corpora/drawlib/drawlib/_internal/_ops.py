"""An implementation whose ``__module__`` claims the package root, which does not bind it (numpy's ``_core``)."""


def _merge(a: int, b: int) -> int:
    return a + b


_merge.__module__ = "drawlib"
