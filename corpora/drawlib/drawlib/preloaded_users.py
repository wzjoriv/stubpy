"""Annotations that reach classes through ``preloaded``'s type-checking-only module aliases."""
from __future__ import annotations

from . import preloaded


def paint() -> preloaded.color.Color:
    """A colour, through ``preloaded.color``."""
    raise NotImplementedError


def tree() -> preloaded.markup.Node:
    """A node, through ``preloaded.markup``."""
    raise NotImplementedError


def reader() -> preloaded.readers.FromFile:
    """A feed reader, through ``preloaded.readers``."""
    raise NotImplementedError
