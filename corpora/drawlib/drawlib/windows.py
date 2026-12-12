"""Annotations naming an alias from a private module (``tuple[int, int]``, a ``type`` on Python 3.10): the stub
writes its value, never an import of the private name."""
from ._internal._spans import Span


def window(span: Span | None = None) -> Span:
    return span or (0, 0)
