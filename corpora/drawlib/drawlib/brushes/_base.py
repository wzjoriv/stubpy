"""Base brushes: one typed, one documented in its docstring, one generic."""
from __future__ import annotations

from typing import Generic, TypeVar

from ..color import Color

T = TypeVar("T")


class Brush:
    """A brush with typed methods."""

    def __init__(self, width: float) -> None:
        self.width = width

    def stroke(self, length: float, *points: tuple[float, float], color: Color | None = None,
               **options: str) -> Color:
        """Draw a stroke."""
        return color or Color(0, 0, 0)

    def blot(self, size: int, /) -> bool:
        """Drop a blot."""
        return size > 0


class DocBrush:
    """A brush typed only by its docstrings."""

    def press(self, force):
        """Press the brush.

        Parameters
        ----------
        force : float
            How hard.

        Returns
        -------
        int
            The mark count.
        """
        return int(force)


class Stamp(Generic[T]):
    """A stamp that prints values of one type."""

    def imprint(self, value: T) -> T:
        """Print *value*."""
        return value

    def imprint_all(self, values: list[T]) -> list[T]:
        """Print each value."""
        return values
