"""Annotations evaluated at run time that hold a forward reference to a ``TYPE_CHECKING`` import (no ``__future__``)."""
import typing

if typing.TYPE_CHECKING:
    from .attributes.protocols import TextSink


class Sink:
    def __init__(self, target: typing.Optional["TextSink"] = None, *, flush: bool = False) -> None:
        self.target = target
        self.flush = flush


Endpoint = typing.Union[str, bytes]  # a runtime alias defined here, used by the inherited field below


class _SinkOptions(typing.TypedDict, total=False):
    endpoint: "typing.Optional[Endpoint]"
    target: "TextSink"  # TYPE_CHECKING only: evaluating the class fails, so every field keeps its written text
