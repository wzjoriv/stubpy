"""Nested classes bound under a second name in their class body, a private nested protocol the body annotates with,
and a nested class whose method returns ``self`` (named from the module before Python 3.11)."""
from __future__ import annotations

from typing import Protocol


class Script:
    pass


class Scripts(Script):
    class Latin(Script):
        pass

    class Greek(Script):
        pass

    Ellas = Greek
    LATIN = Latin


class Renderer:
    class _Cache(Protocol):
        def get(self, key: str) -> object: ...

    cache: _Cache

    class Context:
        def save(self):
            return self
