"""Module ``__getattr__`` / ``__dir__`` hooks bound to values in a module that defines its own ``list`` and ``str``:
the hook signatures must name the builtins as ``builtins.list`` / ``builtins.str``."""
from __future__ import annotations

import builtins

__all__ = ["list", "str"]


def list(tag: builtins.str | None = None) -> builtins.list[builtins.str]:
    return []


class str:
    pass


def _missing(name: builtins.str) -> object:
    raise AttributeError(name)


__getattr__ = _missing
__dir__ = lambda: sorted(__all__)  # noqa: E731
