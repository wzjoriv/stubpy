"""The simulated backend: same names, other signatures."""
from __future__ import annotations

from typing import Any


def Event(blocking: bool = True) -> Any:
    return None


def start(*args: Any, **kwargs: Any) -> None:
    return None
