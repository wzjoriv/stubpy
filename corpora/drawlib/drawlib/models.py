"""Classes a ``dataclass_transform`` makes dataclass-like, three ways: a marked metaclass, a marked base and a marked
decorator. Their annotated attributes are fields, so a default stays ``= ...`` in the stub (without it a type checker
asks for every field); only the marked class itself carries ``@dataclass_transform``."""
from __future__ import annotations

from typing import Any, TypeVar, dataclass_transform

_C = TypeVar("_C")


@dataclass_transform()
class ModelMeta(type):
    pass


class Model(metaclass=ModelMeta):
    def __init__(self, *args: Any, parts: list | None = None, **kwargs: Any) -> None:
        pass


class Frame(Model):
    width: float
    height: float = 1.0


@dataclass_transform()
class Record:
    pass


class Row(Record):
    key: str
    weight: int = 0


@dataclass_transform()
def entity(cls: type[_C]) -> type[_C]:
    return cls


@entity
class Item:
    name: str
    count: int = 1
