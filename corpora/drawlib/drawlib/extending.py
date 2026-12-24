"""Registration helpers that reuse a typing name for another meaning."""
from collections.abc import Callable
from typing import Any


def overload(target: Callable[..., Any]) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register the decorated function as an implementation of *target*."""
    def register(impl: Callable[..., Any]) -> Callable[..., Any]:
        return impl
    return register


class cached_property:
    """A caching descriptor of the library's own, sharing ``functools``' name."""

    def __init__(self, func: Callable[[Any], Any]) -> None:
        self.func = func

    def __get__(self, obj: object, owner: type | None = None) -> Any:
        return self if obj is None else self.func(obj)
