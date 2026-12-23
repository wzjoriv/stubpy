"""Feeds read from files; they import their base from the package, which has it only through a star import."""
from drawlib.feeds import Filtered


class FromFile(Filtered):
    """A feed over the lines of a file."""

    def __init__(self, path: str) -> None:
        self.path = path
