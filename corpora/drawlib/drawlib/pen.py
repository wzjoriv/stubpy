"""Methods whose decorator's annotations give the return type: ``@chainable`` returns the receiver (``Self``),
``@counted`` an ``int``. ``@keyed`` changes the parameters and ``@listed`` returns a type variable the call
solves, so their functions keep their own signatures. ``@logged`` keeps the signature, so stacked with another
decorator the other one decides."""
from __future__ import annotations

from drawlib._chaining import chainable, counted, keyed, listed, logged


class Pen:
    @chainable
    def move(self, dx: float, dy: float = 0.0) -> None:
        pass

    @chainable
    @logged
    def shift(self, dx: float) -> None:
        pass

    @logged
    @chainable
    def nudge(self) -> None:
        pass

    @logged
    @listed
    def trace(self) -> float:
        return 0.0

    @counted
    def tap(self) -> None:
        pass

    @listed
    def stroke(self) -> float:
        return 0.0

    @keyed
    def lookup(self) -> str:
        return ""


@counted
def flush(force: bool = False) -> None:
    pass


@logged
@counted
def flush_all() -> None:
    pass
