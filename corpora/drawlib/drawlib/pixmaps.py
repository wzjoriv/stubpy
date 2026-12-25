"""Reaches ``_qtshim.Pixmap`` through a module imported only for type checkers (PIL's ``Image.toqpixmap``)."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import _qtshim


def to_pixmap(value: str) -> _qtshim.Pixmap:
    from . import _qtshim

    return _qtshim.convert(value)
