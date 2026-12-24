"""``self.background = background`` assigns through :class:`~drawlib.sizing.Sizing`'s property setter: the stub
declares no ``background`` attribute, which would hide the property (svgwriter's ``Document``)."""
from __future__ import annotations

from drawlib.sizing import Sizing


class Sheet(Sizing):
    def __init__(self, background: bool | str = False, title: str = "") -> None:
        self.background = background
        self.title = title
