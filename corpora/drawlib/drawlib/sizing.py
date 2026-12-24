"""A property whose setter takes more than its getter returns, for :mod:`drawlib.sheet` to inherit."""
from __future__ import annotations


class Sizing:
    @property
    def background(self) -> int | None:
        return None

    @background.setter
    def background(self, value: bool | str) -> None:
        pass
