"""Names declared only for type checkers and resolved at run time by a module ``__getattr__`` (svgwriter
components): ``__all__`` does not list them, yet the stub must declare them."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    class _ChartGroup:
        bar: int

        def __getattr__(self, name: str) -> Any: ...

    arc: int
    charts: _ChartGroup

__all__ = ["make"]


def make() -> None:
    pass


def __getattr__(name: str) -> Any:
    raise AttributeError(name)
