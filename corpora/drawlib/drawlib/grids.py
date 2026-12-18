"""A grid that takes part in an array library's dispatch protocols."""

from __future__ import annotations

from typing import Any


class Grid:
    """Cells exported through array dunders."""

    __array_priority__ = 1000

    def __array__(self, dtype: Any = None, copy: bool | None = None) -> list[float]:
        """The cells as a flat list."""
        return []

    def __array_function__(self, func: Any, types: Any, args: Any, kwargs: Any) -> Any:
        """Dispatch an array function."""
        return NotImplemented

    def __array_ufunc__(self, ufunc: Any, method: str, *inputs: Any, **kwargs: Any) -> Any:
        """Dispatch a universal function."""
        return NotImplemented

    def __matmul__(self, other: Grid) -> Grid:
        """The matrix product."""
        return self
