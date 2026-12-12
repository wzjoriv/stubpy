"""A private alias whose value forward-references a class of its own module (grpc ``MetadataType``)."""
from __future__ import annotations

from typing import Union


class Meta:
    """Key-value metadata."""

    def __init__(self, *pairs: tuple[str, str]) -> None:
        self.pairs = pairs


MetaLike = Union["Meta", tuple[tuple[str, str], ...]]
