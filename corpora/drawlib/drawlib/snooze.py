"""Forwarding to a function annotated with a star-imported name of its own module."""
from __future__ import annotations

from .drowse import nap

__all__ = ["doze"]


def doze(**options: object) -> None:
    """Forwards to ``nap``, whose ``delay`` is annotated with the ``Seconds`` ``drowse`` star-imports."""
    nap(**options)  # type: ignore[arg-type]
