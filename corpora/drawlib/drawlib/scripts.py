"""Nested classes bound under a second name in their class body, a private nested protocol the body annotates with,
and a nested class whose method returns ``self`` (named from the module before Python 3.11)."""
from __future__ import annotations

from typing import Generic, Protocol, TypeVar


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


_P = TypeVar("_P")
_Q = TypeVar("_Q")


class Composer(Generic[_P]):
    """A class-level annotation names a nested generic class defined below it."""

    part_factory: type[Part[_P]]

    class Part(Generic[_Q]):
        def value(self) -> _Q: ...

    def __init__(self, part_factory: type[Part[_P]] | None = None) -> None:
        self.part_factory = part_factory or Composer.Part
