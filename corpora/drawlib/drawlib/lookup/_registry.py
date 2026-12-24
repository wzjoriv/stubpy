"""The registry behind :mod:`drawlib.lookup`."""
from __future__ import annotations

import builtins


class Registry:
    def list(self) -> builtins.list[str]:
        return []

    def names(self) -> list[str]:
        return self.list()
