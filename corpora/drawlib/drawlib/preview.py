"""A swatch that notebooks render: the display protocol names start with ``_`` but are public API."""
from __future__ import annotations

from typing import Any


class Swatch:
    _shade: str = "red"
    _repr_html_title: str = ""

    def __init__(self, color: str) -> None:
        self.color = color

    def _repr_svg_(self) -> str:
        return f'<svg><rect fill="{self.color}"/></svg>'

    def _repr_html_(self) -> str:
        return self._helper()

    def _repr_mimebundle_(self, include: Any = None, exclude: Any = None) -> dict[str, str]:
        return {"image/svg+xml": self._repr_svg_()}

    def _ipython_display_(self) -> None:
        pass

    def _ipython_key_completions_(self) -> list[str]:
        return ["color"]

    def _helper(self) -> str:
        return self.color
