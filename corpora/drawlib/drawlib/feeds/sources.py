"""Feeds built from in-memory data; ``Filtered`` reaches the package only through this module's star export."""
from ._base import Filtered


class FromList(Filtered):
    """A feed over a list."""

    def __init__(self, items: list[object]) -> None:
        self.items = items
