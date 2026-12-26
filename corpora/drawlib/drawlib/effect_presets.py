"""Effects registered through a callable instance, whose ``__call__`` aliases an overloaded method."""
from __future__ import annotations

from typing import Callable, Final, ParamSpec, Protocol, overload

from .effects import Element

P = ParamSpec("P")


class StylerFunction(Protocol[P]):
    def __call__(self, element: Element, *args: P.args, **kwargs: P.kwargs) -> None: ...


class EffectFunction(Protocol[P]):
    def __call__(self, element: Element, *args: P.args, **kwargs: P.kwargs) -> None: ...

    def preview(self) -> str: ...


class EffectPresets:
    def __init__(self) -> None:
        self.entries: dict[str, Callable[..., None]] = {}

    @overload
    def register(self, item: StylerFunction[P], /, *, name: str | None = None,
                 replace: bool = False) -> EffectFunction[P]: ...
    @overload
    def register(self, /, *, name: str | None = None,
                 replace: bool = False) -> Callable[[StylerFunction[P]], EffectFunction[P]]: ...
    def register(self, item=None, /, *, name=None, replace=False):
        def add(fn):
            self.entries[name or fn.__name__] = fn
            fn.preview = lambda: fn.__name__
            return fn
        return add if item is None else add(item)

    __call__ = register


class Undoable(Protocol):
    def __call__(self, element: Element) -> None: ...

    def undo(self) -> None: ...


class History:
    def __call__(self, fn: Callable[[Element], None]) -> Undoable:
        fn.undo = lambda: None  # type: ignore[attr-defined]
        return fn  # type: ignore[return-value]


def styled(fn: StylerFunction[P]) -> EffectFunction[P]:
    fn.preview = lambda: "styled"  # type: ignore[attr-defined]
    return fn  # type: ignore[return-value]


EFFECTS = EffectPresets()
effect: Final = EFFECTS
history = History()


@effect
def fire(element: Element, *, animate: bool = True, seed: int = 0) -> None:
    pass


@history
def smoke(element: Element) -> None:
    pass


@styled
def glow(element: Element, *, radius: float = 1.0) -> None:
    pass
