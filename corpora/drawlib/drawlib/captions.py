"""A helper whose ``**font`` forwards to a class that has its own ``font`` parameter, and borrowed methods."""
from typing import Any, TypeVar, overload

from ._internal._typing import Self

CaptionT = TypeVar("CaptionT", bound="Caption")


class Caption:
    """A caption."""

    def __init__(self, content: str, *, font: str | None = None, size: float = 1.0, **extra: Any) -> None:
        self.content = content
        self.font = font

    @classmethod
    def blank(cls, content: str) -> "Caption":
        """A caption with the default font."""
        return cls(content)

    @classmethod
    def titled(cls, content: str) -> Self:
        """A caption in the title font."""
        return cls(content, font="title")

    @classmethod
    def framed(cls: type[CaptionT], content: str) -> CaptionT:
        """A caption in the frame font."""
        return cls(content, font="frame")

    @overload
    @classmethod
    def parse(cls, raw: str) -> "Caption": ...
    @overload
    @classmethod
    def parse(cls, raw: bytes) -> "Caption": ...
    @classmethod
    def parse(cls, raw):
        """A caption read from text or bytes."""
        return cls(raw if isinstance(raw, str) else raw.decode())

    def width(self, scale: float = 1.0):
        """The width of the content at *scale*."""
        return len(self.content) * scale

    def length(self) -> int:
        """The number of characters."""
        return len(self.content)


def _sized(cls: type, size: float = 1.0) -> str:
    """Name a class at a size."""
    return f"{cls.__name__}@{size}"


class CaptionDesk:
    """Methods borrowed from elsewhere."""

    blank = staticmethod(Caption.blank)
    sized = classmethod(_sized)
    titled = staticmethod(Caption.titled)
    framed = staticmethod(Caption.framed)
    parse = staticmethod(Caption.parse)
    width = staticmethod(Caption.width)
    length = property(Caption.length)
    plain = Caption.blank


def caption(content: str, **font: Any) -> Caption:
    """Build a caption from *content* and the font options."""
    return Caption(content, **font)
