"""A helper whose ``**font`` forwards to a class that has its own ``font`` parameter, and borrowed methods."""
from typing import Any


class Caption:
    """A caption."""

    def __init__(self, content: str, *, font: str | None = None, size: float = 1.0, **extra: Any) -> None:
        self.content = content
        self.font = font

    @classmethod
    def blank(cls, content: str) -> "Caption":
        """A caption with the default font."""
        return cls(content)


def _sized(cls: type, size: float = 1.0) -> str:
    """Name a class at a size."""
    return f"{cls.__name__}@{size}"


class CaptionDesk:
    """Methods borrowed from elsewhere."""

    blank = staticmethod(Caption.blank)
    sized = classmethod(_sized)


def caption(content: str, **font: Any) -> Caption:
    """Build a caption from *content* and the font options."""
    return Caption(content, **font)
