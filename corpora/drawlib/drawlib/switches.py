"""An enum that is an enum only for type checkers: ``IntFlag`` under ``TYPE_CHECKING``, a fast stand-in at run time."""
from __future__ import annotations

from typing import TYPE_CHECKING


class _FlagMeta(type):
    def __init__(cls, name, bases, ns):
        for key, value in list(ns.items()):
            if isinstance(value, int) and not key.startswith("_"):
                setattr(cls, key, _Bit(value))
        super().__init__(name, bases, ns)


class _Bit(int):
    pass


class _FastFlag(metaclass=_FlagMeta):
    """Cheap bitwise flags at run time; ``enum.IntFlag`` for type checkers."""


if TYPE_CHECKING:
    from enum import IntFlag

    FastFlag = IntFlag
else:
    FastFlag = _FastFlag


class Passive(FastFlag):
    OFF = 0
    CALLABLES = 1
    SQL = 2

