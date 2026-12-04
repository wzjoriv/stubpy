"""Properties built with ``property(...)`` calls in the class body (svgwriter's placement handles)."""
from __future__ import annotations


class Point:
    pass


class Handle:
    def _named_point(self, name: str) -> Point:
        return Point()

    def _move_point(self, name: str, value: Point) -> None:
        pass

    def _span(self) -> float:
        return 1.0

    center = property(lambda self: self._named_point("center"), lambda self, v: self._move_point("center", v),
                      doc="The center point.")
    span = property(_span)
    tag = property(lambda self: "handle")
