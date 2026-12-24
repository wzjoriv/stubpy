"""Dataclass fields that ``__init__`` takes by keyword or not at all, declared with ``field(...)`` and ``KW_ONLY``."""
import dataclasses
from dataclasses import KW_ONLY, dataclass, field


@dataclasses.dataclass
class Stroke:
    width: float
    cache: str = dataclasses.field(default="", init=False)
    dash: tuple[float, ...] = ()
    cap: str = field(kw_only=True)
    join: str = field(default="miter", kw_only=True)
    opacity: float = 1.0


@dataclass(frozen=True)
class Close:
    relative: bool = field(default=False, kw_only=True)


@dataclass
class Anchor:
    x: float
    _: KW_ONLY
    y: float = 0.0
    label: str


@dataclass(kw_only=True)
class Options:
    name: str
    level: int = field(default=0, kw_only=True)
