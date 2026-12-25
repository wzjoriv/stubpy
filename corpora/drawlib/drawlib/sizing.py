"""A property whose setter takes more than its getter returns, for :mod:`drawlib.sheet` to inherit; an alias that
holds ``None``, for :mod:`drawlib.implicit_none`."""
from __future__ import annotations

from typing import Optional

MaybeSize = Optional[int]


class Sizing:
    @property
    def background(self) -> int | None:
        return None

    @background.setter
    def background(self, value: bool | str) -> None:
        pass
