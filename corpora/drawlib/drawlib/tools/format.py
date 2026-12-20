"""A module that imports an alias only for type checkers; its stub does not re-export it."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._kinds import Callback


def describe(func: Callback | None = None) -> str:
    return getattr(func, "__name__", "")
