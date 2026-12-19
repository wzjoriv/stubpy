"""Encoders whose ``write`` a base class rewraps per subclass, and a method decorated with ``functools.wraps``."""
from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any


class Sheet:
    """A drawing to encode."""


def _raster(kind: str) -> Callable[..., bytes]:
    def exporter(sheet: Sheet, *, scale: float | None = None, dpi: int = 96) -> bytes:
        """Encode *sheet* as *kind*."""
        return kind.encode()
    return exporter


class Encoder:
    """Rewraps each subclass's ``write`` into a checked instance method."""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        function = cls.__dict__["write"].__func__

        @functools.wraps(function)
        def checked(self, data, **options):
            return function(data, **options)

        cls.write = checked


class PngEncoder(Encoder):
    """Encodes to PNG."""

    write = staticmethod(_raster("png"))


def logged(method: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(method)
    def inner(self, *args: Any, **kwargs: Any) -> Any:
        return method(self, *args, **kwargs)
    return inner


class Counter:
    """A method under an ordinary ``functools.wraps`` decorator."""

    @logged
    def bump(self, x: int) -> int:
        return x + 1
