"""A class alias kept out of ``__all__`` that a sibling reaches as ``visits.Visited``."""
from __future__ import annotations

__all__ = ["Visitable"]


class Visitable:
    def visit(self) -> None: ...


Visited = Visitable
