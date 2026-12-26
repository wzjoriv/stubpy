"""A plugin registry whose private hooks the package itself calls from other modules."""
from __future__ import annotations

from collections.abc import Callable


class PluginRegistry:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self._plugins: dict[str, Callable[..., object]] = {}

    def get(self, name: str) -> Callable[..., object]:
        return self._plugins[name]

    def _add_builtin(self, name: str, plugin: Callable[..., object]) -> None:
        self._plugins[name] = plugin

    def _clear(self) -> None:
        self._plugins.clear()

    def _unused(self) -> int:
        return len(self._plugins)
