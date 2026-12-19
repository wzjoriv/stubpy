"""Instances of classes defined inside a function, typed by their nearest public base."""
from __future__ import annotations

__all__ = ["Board", "Sink", "default_sink"]


class Sink:
    def write(self, data: str) -> None:
        pass


def _make() -> Sink:
    class _Inner(Sink):
        pass

    return _Inner()


def _bare():
    class _Plain:
        pass

    return _Plain()


class Board:
    shared = _make()
    loose = _bare()

    def __init__(self) -> None:
        class _Local(Sink):
            pass

        class _Deeper(_Local):
            pass

        self.sink = _Local()
        self.deep = _Deeper()


default_sink = _make()
