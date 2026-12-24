"""Modules other modules reach as ``preloaded.color``; bound only for type checkers (sqlalchemy's util.preloaded)."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import drawlib.markup as _markup
    from drawlib import color as _color
    from drawlib.feeds import feed_readers as _feed_readers

    color = _color
    markup = _markup
    readers = _feed_readers


def preload_module(*deps: str) -> None:
    """Import *deps* lazily; a no-op here."""
