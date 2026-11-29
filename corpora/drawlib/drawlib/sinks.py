"""Annotations evaluated at run time that hold a forward reference to a ``TYPE_CHECKING`` import (no ``__future__``)."""
import typing

if typing.TYPE_CHECKING:
    from .attributes.protocols import TextSink


class Sink:
    def __init__(self, target: typing.Optional["TextSink"] = None, *, flush: bool = False) -> None:
        self.target = target
        self.flush = flush
