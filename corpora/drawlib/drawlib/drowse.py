"""Annotations naming what a star import binds; the module re-exports none of it."""
from __future__ import annotations

from .timing import *  # noqa: F403

__all__ = ["nap"]


def nap(delay: Seconds = 0.0) -> None:  # noqa: F405
    """Annotated with ``Seconds``, bound here only by the star import."""
