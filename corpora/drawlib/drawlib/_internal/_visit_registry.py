"""The run-time decorator behind ``_visits.visits``, typed loosely."""
from __future__ import annotations

from typing import Any, Callable, TypeVar

_F = TypeVar("_F", bound=Callable[..., Any])


def visits(kind: str) -> Callable[[_F], _F]:
    def register(fn: _F) -> _F:
        return fn
    return register
