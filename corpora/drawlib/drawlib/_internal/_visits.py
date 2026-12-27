"""A decorator declared for type checkers only, returning a private protocol other modules never import."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Protocol


class _Visitor(Protocol):
    def __call__(self, node: Any, **kw: Any) -> str: ...


if TYPE_CHECKING:
    def visits(kind: str) -> Callable[[_Visitor], _Visitor]: ...
else:
    from ._visit_registry import visits
