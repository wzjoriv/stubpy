"""Fills its namespace and ``__all__`` at run time from a private module it imports."""
from . import _make

__all__ = []
for _name in ("Dot", "halfway"):
    globals()[_name] = getattr(_make, _name)
    __all__.append(_name)
