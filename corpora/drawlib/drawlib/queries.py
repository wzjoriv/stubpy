"""A subclass narrowing an attribute with ``# type: ignore[assignment]``, which the stub must keep."""
from __future__ import annotations

from typing import Any


class Collection:
    pass


class Appender(Collection):
    pass


class Impl:
    query_class: type[Collection]

    def __init__(self) -> None:
        self.query_class = Collection


class DynamicImpl(Impl):
    query_class: type[Appender]  # type: ignore[assignment]
    extra: Any

    def __init__(self) -> None:
        super().__init__()
        self.query_class = Appender
        self.extra = None
