"""Private base classes a sibling reaches as attributes of this module."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


def renamed(old: str, new: str, func: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)
    wrapper.__name__ = old
    return wrapper


class _FrameReader:
    def read(self) -> bytes:
        return b""


class _FrameWriter:
    def write(self, data: bytes) -> int:
        return len(data)
