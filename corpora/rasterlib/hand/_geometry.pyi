from typing import Protocol, type_check_only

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
