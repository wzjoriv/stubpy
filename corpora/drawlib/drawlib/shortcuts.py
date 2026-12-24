"""A class body declaring a member for type checkers and binding a descriptor at run time: ``if TYPE_CHECKING:
apply: _Settable`` / ``else: apply = _Shortcut()``. The stub keeps the declaration; the descriptor's ``__get__``
hands out a function, which was stubbed as a method (svgwriter's ``filter``)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any


class _Settable:
    def __call__(self, value: str) -> None:
        pass


class _Shortcut:
    def __get__(self, obj: Any, owner: Any = None) -> Any:
        return lambda value: None


class Brush:
    if TYPE_CHECKING:
        apply: _Settable
    else:
        apply = _Shortcut()
