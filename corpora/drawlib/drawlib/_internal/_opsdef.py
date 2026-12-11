"""Binds the implementation under its public name (numpy's ``_core.defchararray``)."""
from ._ops import _merge as merge

__all__ = ["merge"]
