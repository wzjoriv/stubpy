"""A default that is the package's ``bool`` class, as ``numpy.ma`` writes ``make_mask(..., dtype=MaskType)``.

Naming it imported as ``from . import bool`` would rebind ``bool`` for the whole stub, so ``copy: bool`` and
``__eq__ -> bool`` would mean the package's class."""
from __future__ import annotations

import drawlib.scalars as sc

MaskType = sc.bool


def make_mask(m: object, copy: bool = False, dtype: type = MaskType) -> object:
    return m


class Mask:
    def __eq__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        return 0
