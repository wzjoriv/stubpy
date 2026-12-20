"""A generic alias from a private module given arguments, a copied signature under a class named like a typing
form, and a value a generic decorator factory makes."""
from typing import Callable

from .._internal._typing import T
from ._kinds import Encoder, hold, scale

__all__ = ["Literal", "Scaler", "pack", "packer", "held"]


class Literal:
    """Shadows ``typing.Literal`` in this module."""


class Scaler:
    """Copies a signature that uses ``typing.Literal``."""

    run = staticmethod(scale)


def pack(encoder: Encoder[int], fallback: Encoder[T] | None = None) -> Encoder[str]:
    """Each ``Encoder[...]`` is written with its argument in place of the alias's type variable."""
    return lambda s: encoder(len(s))


def _raw(x: int) -> int:
    return x


packer: Callable[[int], int] = _raw
held = hold("held")(_raw)
