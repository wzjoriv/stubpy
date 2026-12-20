"""Overloads decorated by a name that is ``typing.overload`` only for type checkers."""
from __future__ import annotations

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import overload
else:
    from ._typing import overload

__all__ = ["Picker"]


class Picker:
    @overload
    def pick(self, key: int) -> None: ...
    @overload
    def pick(self, key: str) -> str: ...
    def pick(self, key):
        return key if isinstance(key, str) else None
