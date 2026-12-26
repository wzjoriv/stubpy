"""Effects made by decorators that change the signature, and a registry called through a method alias."""
from __future__ import annotations

import functools
from typing import Callable, Protocol, TypeVar, overload

F = TypeVar("F", bound=Callable[..., object])


class Element:
    pass


class EffectFunction(Protocol):
    def __call__(self, element: Element, *, strength: float = 1.0) -> None: ...


Tint = Callable[..., None]


def effect(fn: Callable[[Element], None]) -> EffectFunction:
    @functools.wraps(fn)
    def run(element: Element, *, strength: float = 1.0) -> None:
        fn(element)
    return run


def tint(fn: Callable[[Element], None]) -> Tint:
    @functools.wraps(fn)
    def run(*args: object, **kwargs: object) -> None:
        fn(args[0])  # type: ignore[arg-type]
    return run


@effect
def fire(element: Element) -> None:
    pass


@tint
def sepia(element: Element) -> None:
    pass


class Registry:
    def __init__(self) -> None:
        self.entries: dict[str, Callable[..., object]] = {}

    @overload
    def register(self, fn: F, /) -> F: ...
    @overload
    def register(self, *, name: str) -> Callable[[F], F]: ...
    def register(self, fn=None, /, *, name=None):
        if fn is not None:
            self.entries[fn.__name__] = fn
            return fn
        def wrap(f):
            self.entries[name] = f
            return f
        return wrap

    __call__ = register

    def clear(self) -> None:
        self.entries.clear()

    reset = clear


registry = Registry()


@overload
def scale(value: int) -> int: ...
@overload
def scale(value: float) -> float: ...
def scale(value):
    return value * 2


rescale = scale
