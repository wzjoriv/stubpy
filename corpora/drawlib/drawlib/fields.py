"""Special-class fields typed with aliases that evaluating them (no ``__future__`` import) would expand."""

from collections.abc import Sequence
from dataclasses import InitVar, dataclass
from typing import NamedTuple, TypedDict

Point = tuple[float, float]
Scalar = int | float


@dataclass
class Marker:
    at: Point
    size: Scalar = 1
    scale: InitVar[Scalar] = 1

    def __post_init__(self, scale: Scalar) -> None:
        self.size *= scale


@dataclass
class Polyline(Marker):
    points: Sequence[Point] = ()


class Span(NamedTuple):
    start: Point
    width: Scalar = 0


class Hints(TypedDict, total=False):
    anchor: Point
    weight: Scalar
