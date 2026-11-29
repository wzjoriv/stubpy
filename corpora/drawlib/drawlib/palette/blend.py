"""Colour blending."""
from __future__ import annotations

import dataclasses
import enum
import typing
from collections import namedtuple

from .._internal import _typing as _t  # noqa: F401  (the module, as a namespace)
from .._internal._typing import Number, P  # P: a ParamSpec defined in another module
from .._internal._typing import Points as _Points

if typing.TYPE_CHECKING:
    from . import _shading

__all__ = ["DARK", "LIGHT", "MULTIPLY", "Channel", "Flag", "Mask", "Mode", "NORMAL", "Path", "PresetAccessor", "Shades", "ToneShades", "Stop", "BoldMask", "Blender", "HashedMask", "Effect", "Effects", "Gradient", "LinearGradient", "Sample", "Swatch", "Tone", "TintedMask", "mix", "opacity"]


class Mode(enum.Enum):
    """Blend modes."""

    NORMAL = 1
    MULTIPLY = 2


NORMAL, MULTIPLY = tuple(Mode)
LIGHT, (DARK, _SHADOW) = "#eeeeee", ("#222222", 0.4)


def mix(a: str, b: str, t: float = 0.5, mode: Mode = Mode.NORMAL) -> str:
    """Blend two hex colours."""
    return a if t < 0.5 else b


class Flag(enum.IntFlag):
    """A local class named like an enum base: the stub must not import enum.Flag."""

    BOLD = 1


class Mask:
    """Element-wise comparisons, like an array."""

    def __eq__(self, other: object) -> Mask:  # type: ignore[override]
        return self

    def __ne__(self, other: object) -> Mask:  # type: ignore[override]
        return self


def opacity(level: Number) -> Number:
    """An alias imported from the package's own private module keeps its name."""
    return level


class Channel(str, enum.Enum):
    """A str-mixin enum: its stub declares the enum's ``__new__(cls, value: str)``."""

    RED = "r"
    GREEN = "g"


Path = _Points  # an alias imported under a private name and re-bound (aiohttp's Query = _Query)

_S = typing.TypeVar("_S")

if typing.TYPE_CHECKING:

    class Stop(typing.TypedDict, typing.Generic[_S]):
        """Generic only for type checkers (click's ChoiceInfoDict)."""

        offset: float
        value: _S

else:

    class Stop(typing.TypedDict):
        offset: float
        value: typing.Any


class TintedMask(Mask):
    """A deliberate override the source marks for type checkers; the stub keeps the mark."""

    def scaled(self, factor: float) -> Mask:
        return self


class BoldMask(TintedMask):
    def scaled(  # type: ignore[override]
        self, factor: float, *, axis: int
    ) -> BoldMask:
        return self


class HashedMask(Mask):
    """Restores hashing that the base's ``__eq__`` turned off."""

    def __hash__(self) -> int:
        return 0


class Blender:
    """A base whose method is a placeholder: it raises until a subclass overrides it."""

    def blend(self, a, b):
        raise NotImplementedError


def _fail(message: str):
    raise ValueError(message)


class Tone(enum.Enum):
    """An enum member annotated ``Final`` (xarray's sentinel)."""

    token: typing.Final = 0


class Sample:
    """An instance attribute declared ``Final`` without a type."""

    def __init__(self, value: str) -> None:
        self.value: typing.Final = value


_SwatchBase = namedtuple("_SwatchBase", ["name", "hex"])
Swatch = namedtuple("Swatch", [*_SwatchBase._fields, "alpha"])  # fields computed at runtime (django)


_P = typing.ParamSpec("_P")
_R = typing.TypeVar("_R")


class Effect(typing.Generic[_P, _R]):
    """A descriptor generic over a ParamSpec (svgwriter's accessors)."""

    def __init__(self, fn: typing.Callable[typing.Concatenate[typing.Any, _P], _R]) -> None:
        self.fn = fn

    def __get__(self, obj: object, owner: type | None = None) -> typing.Callable[_P, _R]:
        return self.fn  # type: ignore[return-value]


def _glow(self, radius: float = 2.0) -> str:
    return ""


class Effects:
    glow = Effect(_glow)


_A_co = typing.TypeVar("_A_co", covariant=True)


class _Preset(typing.Generic[_P]):
    """A method decorator whose ``__get__`` returns the method's parameters bound to the accessor's type."""

    def __init__(self, fn: typing.Callable[typing.Concatenate[typing.Any, _P], object]) -> None:
        self.fn = fn

    def __get__(self, obj: PresetAccessor[_R], owner: type | None = None) -> typing.Callable[_P, _R]:
        raise NotImplementedError


class _Behavior(typing.Generic[P]):
    """Like ``_Preset`` for functions taking an element and a time before their own parameters."""

    def __init__(self, fn: typing.Callable[typing.Concatenate[typing.Any, float, P], object]) -> None:
        self.fn = fn

    def __get__(self, obj: PresetAccessor[_R], owner: type | None = None) -> typing.Callable[P, _R]:
        raise NotImplementedError


def _behavior(fn: typing.Callable[typing.Concatenate[typing.Any, float, P], object]) -> _Behavior[P]:
    return _Behavior(fn)


class PresetAccessor(typing.Generic[_A_co]):
    pass


class _ShadeNames(PresetAccessor[_A_co]):
    @_Preset
    def darken(self, amount: float = 0.1, *, keep_alpha: bool = True) -> object:
        return None

    if typing.TYPE_CHECKING:  # assignments only type checkers see; _shading is never imported at runtime
        lighten = _Preset(_shading.lighten)
        pulse = _behavior(_shading.pulse)


class Shades(_ShadeNames[_A_co]):
    pass


class ToneShades(_ShadeNames["Gradient"]):
    pass


@dataclasses.dataclass(frozen=True)
class Gradient:
    """A frozen dataclass base."""

    name: str
    stops: int = 2
    cache: list[str] = dataclasses.field(init=False)


class LinearGradient(Gradient):
    """A plain subclass: not a dataclass of its own."""
