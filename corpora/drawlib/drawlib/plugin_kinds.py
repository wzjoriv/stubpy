"""A registry subclass that registers its built-ins through the private hook of its base."""
from __future__ import annotations

from ._internal._plugins import PluginRegistry


class FilterRegistry(PluginRegistry):
    def __init__(self) -> None:
        super().__init__("filter")
        self._add_builtin("none", lambda value: value)

    def _local(self) -> None:
        pass
