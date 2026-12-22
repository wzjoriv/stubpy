"""A helper whose ``**font`` forwards to a class that has its own ``font`` parameter."""
from typing import Any


class Caption:
    """A caption."""

    def __init__(self, content: str, *, font: str | None = None, size: float = 1.0, **extra: Any) -> None:
        self.content = content
        self.font = font


def caption(content: str, **font: Any) -> Caption:
    """Build a caption from *content* and the font options."""
    return Caption(content, **font)
