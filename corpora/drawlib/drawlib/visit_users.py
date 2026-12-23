"""Uses a name its sibling leaves out of ``__all__``, through the module: ``visits.Visited``."""
from __future__ import annotations

from . import visits


class Walk(visits.Visited):
    def step(self, to: visits.Visited) -> None: ...
