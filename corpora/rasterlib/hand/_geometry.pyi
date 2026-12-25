from typing import Final, Generic, Literal as L, Protocol, TypeVar, type_check_only

_N = TypeVar("_N")

@type_check_only
class PointLike(Protocol):
    x: float
    y: float

class Point:
    x: float
    y: float
    def __init__(self, x: float = 0.0, y: float = 0.0) -> None: ...
    def scale(self, factor: float, /) -> Point: ...

def distance(a: Point, b: Point) -> float: ...
def quadrant(point: PointLike) -> int: ...

@type_check_only
class _Blend(Generic[_N]):
    def __call__(self, x: float, /) -> float: ...

blend: Final[_Blend[L["blend"]]]
