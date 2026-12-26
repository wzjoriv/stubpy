"""A class decorator marked by ``dataclass_transform`` on its first overload, usable bare or called with a
registry name; the stub keeps it on each class so a type checker synthesizes the fields' ``__init__``. The
decorator also sets ``parameters`` on each class at run time, which must not become a field."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar, dataclass_transform, overload

_C = TypeVar("_C", bound=type)
_REGISTRY: dict[str, type] = {}


class Chart:
    def __init__(self, *args: Any, parts: list | None = None, **kwargs: Any) -> None:
        pass


@overload
@dataclass_transform()
def component(target: _C, /) -> _C: ...
@overload
def component(name: str | None = None, /, *, frozen: bool = False) -> Callable[[_C], _C]: ...
def component(target_or_name: Any = None, /, *, frozen: bool = False) -> Any:
    def register(cls: Any) -> Any:
        _REGISTRY[getattr(cls, "__name__", "")] = cls
        cls.parameters = tuple(getattr(cls, "__annotations__", {}))  # run-time only: no field
        return cls
    return register(target_or_name) if isinstance(target_or_name, type) else register


def _name() -> str:
    return "charts.pie"


@component("charts.bar")
class Bar(Chart):
    data: Any
    width: float = 400
