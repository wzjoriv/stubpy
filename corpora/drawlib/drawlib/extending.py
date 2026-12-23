"""Registration helpers that reuse a typing name for another meaning."""
from collections.abc import Callable
from typing import Any


def overload(target: Callable[..., Any]) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register the decorated function as an implementation of *target*."""
    def register(impl: Callable[..., Any]) -> Callable[..., Any]:
        return impl
    return register
