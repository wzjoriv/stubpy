"""Class bodies declaring a member for type checkers and binding a descriptor at run time.

``if TYPE_CHECKING: apply: _Settable`` / ``else: apply = _Shortcut()``: the stub keeps the declaration; the
descriptor's ``__get__`` hands out a function, which was stubbed as a method.

``if TYPE_CHECKING: hatch = _settable(Hatch)``: the helper builds a ParamSpec descriptor whose ``__get__`` calls like
``Hatch`` and whose ``__set__`` takes a reference. A method would make the member read-only, so the stub keeps the
call and the helper's ``TYPE_CHECKING`` definitions."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, ParamSpec, Protocol, TypeVar

P = ParamSpec("P")
R = TypeVar("R")
R_co = TypeVar("R_co", covariant=True)


class _Settable:
    def __call__(self, value: str) -> None:
        pass


class _Shortcut:
    def __init__(self, made: Any = None) -> None:
        self.made = made

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        return self.made or (lambda value: None)


class Hatch:
    def __init__(self, angle: float, *, spacing: float = 4.0) -> None:
        self.angle = angle


if TYPE_CHECKING:
    class _Assignable(Protocol[P, R_co]):
        def __get__(self, owner: Any, owner_type: type | None = None) -> Callable[P, R_co]: ...
        def __set__(self, owner: Any, value: str | Hatch | None) -> None: ...

    def _settable(cls: Callable[P, R]) -> _Assignable[P, R]: ...


class Brush:
    if TYPE_CHECKING:
        apply: _Settable
        hatch = _settable(Hatch)
    else:
        apply = _Shortcut()
        hatch = _Shortcut(Hatch)
