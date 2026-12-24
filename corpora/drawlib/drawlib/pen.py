"""Methods whose decorator's annotations give the return type: ``@chainable`` returns the receiver (``Self``),
``@counted`` an ``int``. ``@keyed`` changes the parameters and ``@listed`` returns a type variable the call
solves, so their functions keep their own signatures."""
from __future__ import annotations

from drawlib._chaining import chainable, counted, keyed, listed


class Pen:
    @chainable
    def move(self, dx: float, dy: float = 0.0) -> None:
        pass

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
