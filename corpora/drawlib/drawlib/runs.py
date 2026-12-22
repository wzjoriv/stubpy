"""Imports a module alias from a private sibling that only imports it (the stub must import the module itself)."""
from __future__ import annotations

from ._seqs import cabc


def total(values: cabc.Sequence[float]) -> float:
    """Sum *values*."""
    return sum(values)
