"""Class attributes annotated as callables and bound to functions: the stub keeps the declared type only."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

__all__ = ["Tool"]


class Tool:
    def _unhandled(self, *args: str) -> None:
        raise NotImplementedError

    press: Callable[..., None] = _unhandled
    release: Callable[..., None] = _unhandled
    loads: Callable[[str], Any] = json.loads
