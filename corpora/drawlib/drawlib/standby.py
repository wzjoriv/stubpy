"""Forwarding to a private function of a sibling module, reached through the module."""
from __future__ import annotations

from . import _errors

__all__ = ["wait"]


def wait(**options: object) -> None:
    """Forwards to ``_errors._wait``, whose ``slot`` is annotated with a class the stub of ``_errors`` drops."""
    _errors._wait(**options)  # type: ignore[arg-type]
