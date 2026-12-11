"""Forwarding to functions of a sibling module, through the module and by a name this module rebinds."""
from __future__ import annotations

from . import _errors
from .timing import linger

__all__ = ["Seconds", "rest", "wait"]

Seconds = str


def wait(**options: object) -> None:
    """Forwards to ``_errors._wait``, whose ``slot`` is annotated with a class the stub of ``_errors`` drops."""
    _errors._wait(**options)  # type: ignore[arg-type]


def rest(**options: object) -> None:
    """Forwards to ``linger``, whose ``delay`` is annotated with ``timing.Seconds``, not this module's."""
    linger(**options)  # type: ignore[arg-type]
