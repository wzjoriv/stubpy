"""Rows whose module binds ``overload`` to a registration decorator and reaches typing's as ``pt.overload``."""
import typing as pt

from .extending import cached_property, overload


class Rows:
    """Rows of integers."""

    @pt.overload
    def __getitem__(self, i: int) -> int: ...
    @pt.overload
    def __getitem__(self, i: slice) -> list[int]: ...
    def __getitem__(self, i):
        return 0 if isinstance(i, int) else []

    def pick(self, i: int) -> int:
        """The row at *i*."""
        return 0

    @cached_property
    def size(self) -> int:
        """The number of rows, computed once."""
        return 0


class NamedRows(Rows):
    """Rows also picked by name: a deliberate override its first ``@overload`` line silences."""

    @pt.overload  # type: ignore[override]
    def pick(self, i: str) -> int: ...
    @pt.overload
    def pick(self, i: bytes) -> int: ...
    def pick(self, i):
        return 0


@pt.overload
def first(rows: Rows, n: None = None) -> int: ...
@pt.overload
def first(rows: Rows, n: int) -> list[int]: ...
def first(rows, n=None):
    """The first row, or the first *n* rows."""
    return 0 if n is None else []


@overload(len)
def rows_len(rows: Rows) -> int:
    """The number of rows."""
    return 0
