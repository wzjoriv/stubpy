"""Instance attributes typed from parameters that name a module type variable, and variadic overrides of a typed
method that never pass their variadics on, or pass only ``**kwargs``."""
from __future__ import annotations

from typing import Generic, NoReturn, TypeVar

_T = TypeVar("_T")


class Box(Generic[_T]):
    def __init__(self, item: _T) -> None:
        self.item = item


class Tray:
    """Not generic: ``_T`` in ``__init__`` is the method's own, so the attribute cannot keep it."""

    def __init__(self, box: Box[_T], label: str) -> None:
        self.box = box
        self.label = label

    def drop(self, a: int, b: str) -> None:
        pass


class DeepTray(Tray):
    def __init__(self, box: Box[_T], label: str) -> None:
        super().__init__(box, label)
        self.inner = box


class TypedTray(Box[_T]):
    """Binds ``_T`` through its generic base, so its attributes keep it."""

    def __init__(self, item: _T, box: Box[_T]) -> None:
        super().__init__(item)
        self.box = box


class SealedTray(Tray):
    def drop(self, *args: object, **kwargs: object) -> NoReturn:
        raise NotImplementedError()


class LooseTray(Tray):
    def drop(self, *args, **kwargs):
        raise NotImplementedError()


class StubTray(Tray):
    """A ``...`` body counts as forwarding to the base, but ``*args`` is kept, so the base's parameters cannot follow it."""

    def drop(self, *args, **kwargs): ...


class KeyedTray(Tray):
    """Keeps ``*args``, so the base's parameters, reached only by keyword, cannot follow it."""

    def drop(self, *args, **kwargs):
        super().drop(**kwargs)
