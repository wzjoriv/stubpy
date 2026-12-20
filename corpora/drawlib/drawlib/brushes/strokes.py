"""Overrides that leave out their types."""
from __future__ import annotations

from ._base import Brush, DocBrush, Nozzle, Stamp


class Pen(Brush):
    """Typed base, untyped override."""

    def __init__(self, width, nib=1):
        super().__init__(width)
        self.nib = nib

    def stroke(self, length, *points, color=None, **options):
        return super().stroke(length, *points, color=color, **options)

    def blot(self, size, /):
        return size > 1


class Quill(Pen):
    """Two levels down; ``smear`` is new and ``amount`` renames ``size``."""

    def stroke(self, length, *points, color=None, smear="soft", **options):
        return super().stroke(length, *points, color=color, **options)

    def blot(self, amount, /):
        return amount > 2


class Airbrush(Brush):
    """Keeps its own types where it writes them."""

    def stroke(self, length: object, *points, color=None, **options):
        return super().stroke(float(length), *points, color=color, **options)


class DocPen(DocBrush):
    """Docstring-typed base, untyped override."""

    def press(self, force):
        return 2 * int(force)


class SealStamp(Stamp[int]):
    """A generic base given a concrete argument."""

    def imprint(self, value):
        return value

    def imprint_all(self, values):
        return values


class FineNozzle(Nozzle):
    """An untyped override of an overloaded base, which gives no single signature to take."""

    def spray(self, mist):
        return mist
