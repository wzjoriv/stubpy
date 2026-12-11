"""Names written only in receiver annotations (``self: Protocol``, ``self: Box[Optional[_T]]``)."""
from __future__ import annotations

from typing import Generic, Optional, TypeVar, overload

from .protocols import Drawer

_T = TypeVar("_T")


class Commands:
    def draw(self: Drawer, n: int) -> None:
        return None


class Box(Generic[_T]):
    @overload
    def first(self: Box[Optional[_T]], key: int) -> int: ...
    @overload
    def first(self: Box[_T], key: str) -> str: ...
    def first(self, key):
        return key

