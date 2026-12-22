"""The same module alias, imported from the private sibling only for type checking."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._seqs import cabc


def every(values: cabc.Iterable[int], step: int = 2) -> list[int]:
    """Every *step*-th item of *values*."""
    return list(values)[::step]
