"""Classes a module only binds at run time, filling ``globals()`` from a table, and a variable bound to a class by
an expression (numpy's ``numerictypes``: ``globals()[key] = allTypes[key]`` and ``generic = allTypes["generic"]``)."""
import collections
from collections import OrderedDict
from fractions import Fraction

__all__ = ["describe", "Counter", "Tally"]


def _scalar() -> type:
    class Scalar:
        size: int = 1

        def scaled(self, k: int) -> int:
            return self.size * k

    Scalar.__module__ = "drawlib"  # a home that does not bind it, as numpy's scalar types claim ``numpy``
    return Scalar


_table: dict[str, type] = {"ordered": OrderedDict, "ratio": Fraction, "Scalar": _scalar()}
_table["scalar"] = _table["Scalar"]


def describe() -> str:
    return "kinds"


for _key in _table:
    globals()[_key] = _table[_key]
    __all__.append(_key)
del _key

Counter = getattr(collections, "Counter")


class Tally(Counter):
    pass
