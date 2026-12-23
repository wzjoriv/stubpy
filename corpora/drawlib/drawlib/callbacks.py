"""Protocols whose receiver is not ``self`` because a parameter is called ``self``."""
from __future__ import annotations

from typing import Any, Protocol, TypeVar

_T_co = TypeVar("_T_co", covariant=True)


class Getter(Protocol[_T_co]):
    def __call__(s, self: Any, /) -> _T_co: ...


class Setter(Protocol):
    def __call__(s, self: Any, value: int, /) -> None: ...

    def reset(this, x: int) -> None: ...
