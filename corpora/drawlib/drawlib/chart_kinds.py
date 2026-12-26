"""Classes decorated by a ``dataclass_transform`` function imported from a sibling: bare, called, through the
module and with an argument the stub cannot evaluate."""
from __future__ import annotations

from typing import Any

from drawlib import charting
from drawlib.charting import Chart, _name, component


@component
class Line(Chart):
    points: list[float]
    smooth: bool = False


@charting.component("charts.area", frozen=True)
class Area(Chart):
    fill: str = "none"


@component(_name(), frozen=True)
class Pie(Chart):
    data: Any
