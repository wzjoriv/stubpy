"""Module ``__getattr__`` / ``__dir__`` hooks (PEP 562) bound to what a factory returns, not written with ``def``."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


def _public_dir(namespace: dict[str, Any]) -> Callable[[], list[str]]:
    return lambda: sorted(n for n in namespace if not n.startswith("_"))


def _lazy(namespace: dict[str, Any]) -> Callable[[str], Any]:
    def getter(name: str) -> Any:
        raise AttributeError(name)
    return getter


VALUE = 1
__dir__ = _public_dir(globals())
__getattr__ = _lazy(globals())
