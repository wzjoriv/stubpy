"""A generic registry written with string annotations (``from __future__``), as svgwriter's."""
from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class Registry(Generic[T]):
    def get(self, name: str) -> T:
        raise KeyError(name)

    def list(self, kind: str | None = None) -> list[str]:
        return []
