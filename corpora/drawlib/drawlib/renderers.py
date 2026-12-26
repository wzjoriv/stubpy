"""A module-level registry instance filled through its private hook."""
from __future__ import annotations

from ._internal._plugins import PluginRegistry

RENDERERS = PluginRegistry("renderer")


def _plain(value: object) -> str:
    return str(value)


RENDERERS._clear()
RENDERERS._add_builtin("plain", _plain)
