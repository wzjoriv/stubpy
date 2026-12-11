"""Overloads with no implementation in a Protocol, and a decorator on an overload variant (svgwriter components)."""
from __future__ import annotations

from typing import Any, Protocol, overload

from typing_extensions import dataclass_transform


class Drawer(Protocol):
    @overload
    def __call__(self, size: int) -> int: ...
    @overload
    def __call__(self, size: str) -> str: ...


@overload
@dataclass_transform()
def component(cls: type) -> type: ...
@overload
def component(*, frozen: bool) -> Any: ...
def component(cls=None, *, frozen=False):
    return cls
