"""Named swatches."""
from __future__ import annotations

__all__ = ["swatch", "WHITE"]

WHITE = "#ffffff"


def swatch(name: str) -> str:
    """The hex value of a named swatch."""
    return WHITE if name == "white" else "#000000"
