"""Annotations naming an alias that no statement in the module binds (it is set through ``globals()``): the
stub cannot write the name, so each type is written from its run-time value."""
from collections import OrderedDict
from decimal import Decimal
from typing import overload

globals().update(_Ordered=OrderedDict, _Exact=Decimal)


def ordered(size: int) -> _Ordered:  # noqa: F821
    return OrderedDict()


class Ledger:
    def total(self, scale: _Exact) -> _Exact:  # noqa: F821
        return scale

    @overload
    def get(self, key: int) -> _Exact: ...  # noqa: F821
    @overload
    def get(self, key: str) -> _Ordered: ...  # noqa: F821
    def get(self, key):
        return key


@overload
def pick(key: int) -> _Exact: ...  # noqa: F821
@overload
def pick(key: str) -> _Ordered: ...  # noqa: F821
def pick(key):
    return key
