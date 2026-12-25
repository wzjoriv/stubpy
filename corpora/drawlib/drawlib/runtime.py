"""Runtime state that is awkward to inspect: lazy settings, context proxies, odd attribute names."""
from __future__ import annotations

import decimal
import importlib
import inspect
import types
import typing

from collections import namedtuple
from typing import TYPE_CHECKING, Any, Final, Generic, NamedTuple, Type, TypedDict, TypeVar, Union

from . import Glyph
from . import _predict as pred
from .compat import MutableMapping

codec = importlib.import_module("json")
BUILD = ".".join(map(str, (1, 2)))  # public, computed: Incomplete from source, str when imported


def _tinted(name: str):
    def paint(alpha: float = 1.0) -> str:
        return f"{name}/{alpha}"
    return paint


crimson = _tinted("crimson")  # a function made at run time: a def when imported, Incomplete from source
globals()["vermilion"] = _tinted("vermilion")  # names only the run time binds: in the stub when imported
globals()["TINTS"] = 2
globals()["and"] = _tinted("and")  # pyarrow.compute binds keyword names too: a stub cannot declare them
globals()["Shade"] = type("Shade", (str,), {})  # a class a factory builds: left out unless listed

if TYPE_CHECKING:
    from datetime import tzinfo  # used only by a property return below
    from typing import TypeAlias

    from typing_extensions import Buffer, NotRequired, Unpack

    class ExportOptions(TypedDict, total=False):
        """Options only type checkers see; nothing defines them at runtime."""

        dpi: int
        background: str

    PixelData: TypeAlias = bytes | Buffer


class SettingsNotConfigured(Exception):
    """Raised when the settings are read before :func:`configure`."""


class _LazySettings:
    """Settings that load on first attribute access and raise until configured."""

    _wrapped: dict[str, Any] | None = None

    def __getattribute__(self, name: str) -> Any:
        if object.__getattribute__(self, "_wrapped") is None:
            raise SettingsNotConfigured(f"settings.{name} read before configure()")
        return object.__getattribute__(self, "_wrapped")[name]


class _ContextProxy:
    """The current drawing context; only usable inside ``with Document(...)``."""

    def __getattr__(self, name: str) -> Any:
        raise RuntimeError("Working outside of a drawing context.")

    @property
    def __class__(self) -> type:  # type: ignore[override]
        raise RuntimeError("Working outside of a drawing context.")


VERSION = "1.4.0+local"
SHORT_VERSION = VERSION.split("+")[0]
READ, WRITE = 1, 2
MODE = READ | WRITE

settings = _LazySettings()
current = _ContextProxy()


def configure(**options: Any) -> None:
    """Load the settings."""
    object.__setattr__(settings, "_wrapped", dict(options))


class Point(NamedTuple):
    x: float
    y: float


class Style(TypedDict, total=False):
    fill: str
    stroke: str


def from_tuple(cls: Type["NamedTuple"], values: tuple[float, ...]) -> Type["NamedTuple"]:
    """Build *cls* from *values*; the first parameter of a module function may be named ``cls``."""
    return cls


def element(tag: str, **attrs: Any) -> dict[str, Any]:
    """An element whose attributes include the Python keyword ``class``."""
    return {"tag": tag, "class": attrs["class"], "id": attrs["id"]}


def legend(shadow=None, loc="best", offset=(0.0, 0.0)):
    """Place a legend.

    Parameters
    ----------
    shadow : None, bool or dict
        Whether to draw a shadow, or its properties.
    offset : (float, float)
        Shift from the anchor, in points.
    loc : {'best', 'upper right', 'lower left'}
        Where to place it.

    Returns
    -------
    list of str
        The legend entries.
    """
    return []


class Token:
    """A token whose fields include a keyword name, as code generators produce."""

    __slots__ = ("value", "return")

    def __init__(self, value: str) -> None:
        self.value = value
        setattr(self, "return", None)


class Registry(MutableMapping[str, Any]):
    """Named styles; mutable, so unhashable."""

    __hash__ = None  # type: ignore[assignment]

    def __init__(self) -> None:
        self._items: dict[str, Any] = {}

    def __getitem__(self, key: str) -> Any:
        return self._items[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._items[key] = value

    def __delitem__(self, key: str) -> None:
        del self._items[key]

    def __iter__(self):
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)


def export(data: PixelData, **options: Unpack[ExportOptions]) -> None:
    """Write *data* with the options type checkers know about."""


class Canvas:
    """A canvas whose renderer class is nested and created through ``self``."""

    class Renderer:
        """Draws one canvas."""

    def __init__(self) -> None:
        self.renderer = self.Renderer()
        self.encoder = codec.JSONEncoder()

    def encode(self, value: object, encoder: codec.JSONEncoder | None = None) -> str:
        """Encode *value* with the canvas's encoder or *encoder*."""
        return (encoder or self.encoder).encode(value)


class DrawError(Exception):
    """Raised by drawing calls; documented as ``drawlib.DrawError``."""

    __module__ = "drawlib"


class ClipError(DrawError):
    """Raised when a shape falls outside the clip path."""


class URL:
    """A resource location."""


StrOrURL = Union[str, URL]


class Outline(Glyph.Glyph):
    """A glyph drawn as its outline; the base lives in a module of the same name."""


def _prototype() -> Glyph.Glyph:
    return Glyph.Glyph()


PROTOTYPE = _prototype()  # a Glyph.Glyph; the bare name Glyph here is the module (Pillow's Palm8BitColormapImage)


def fetch(source: StrOrURL) -> bytes:
    """Read *source*."""
    return b""


TagInfo = namedtuple("TagInfo", "value name")
TagSpan = namedtuple("TagSpan", "start, stop")  # comma-separated field names (numba)
TagMark = namedtuple("TagMark", "where")


class Selection:
    """A selection whose source text is fixed once set."""

    source: Final

    def __init__(self, source: str) -> None:
        self.source = source


class Norm:
    """Maps data values to [0, 1]."""

    def __call__(self, value: float) -> float:
        return value


def with_scale(scale: str):
    """Class decorator that wraps a norm class in a scaled subclass of the same name."""
    def wrap(cls: type) -> type:
        scaled = type(cls.__name__, (cls,), {"scale": scale})
        scaled.__qualname__ = cls.__qualname__
        scaled.__module__ = cls.__module__
        return scaled
    return wrap


@with_scale("log")
class LogNorm(Norm):
    """A norm on a logarithmic scale."""


class _Lookup:
    """A descriptor standing in for a dunder, as context proxies use."""

    def __get__(self, obj: object, owner: type | None = None) -> _Lookup:
        return self

    def __call__(self, *args: Any) -> Any:
        return None


class Proxy:
    """Forwards attribute access through descriptors."""

    __getattr__ = _Lookup()
    __setattr__ = _Lookup()


def round_to(value, step=decimal.Decimal("0.01"), encoder=codec.JSONEncoder):
    """Round *value* to *step*; the defaults are an instance of a library type and a class."""
    return value


class Model:
    """A fitted model whose prediction lives in a helper module."""

    def predict(self, x=None, transform=True, **kwargs):
        return pred.predict(self, x=x, transform=transform, **kwargs)


def relationship(Id=None, Type=None, type=None, Target=None):
    """A link; ``type`` is a shorthand for a full ``Type`` URL (openpyxl's naming)."""
    return None


class Shape:
    """Takes its attributes as keywords through one generic ``__init__``."""

    def __init__(self, *children: Any, **attributes: Any) -> None:
        self.children = children
        self.attributes = attributes


class Circle(Shape):
    """Advertises its real keywords with a class-level ``__signature__``."""


_P = inspect.Parameter
Circle.__signature__ = inspect.Signature([
    _P("children", _P.VAR_POSITIONAL, annotation=Any),
    _P("r", _P.KEYWORD_ONLY, default=0.0, annotation=float),
    _P("fill", _P.KEYWORD_ONLY, default=None, annotation=str | None),
])


_T = TypeVar("_T")


class _Role(Generic[_T]):
    """A role an argument can play."""


if TYPE_CHECKING:
    class Rows(Generic[_T]):
        """Rows of *_T*, generic only for type checkers."""
else:
    class Rows:
        """Rows; subscripting returns the class itself at runtime."""

        def __class_getitem__(cls, item: object) -> type:
            return cls


class Query(Rows[int]):
    """A query returning ints."""


RowArgument = Union[_Role[_T], "Rows[_T]", Type[_T]]


def header_property(key: str) -> Any:
    """A property reading one header, used with an annotation in the class body (werkzeug's ``csp_property``)."""
    return property(lambda self: self.headers.get(key))


class Policy:
    """Policy headers exposed as typed properties."""

    base_uri: str | None = header_property("base-uri")

    def __init__(self) -> None:
        self.headers: dict[str, str] = {}


class Fit(namedtuple("Fit", "slope intercept")):
    """A fit result whose fields are re-exposed as properties (scipy's tuple bunches)."""

    @property
    def slope(self) -> float:
        return self[0]


_Counts = namedtuple("Counts", "hits misses", module="_frozen_importlib")


class Counts(_Counts):
    """Counters on a tuple base whose ``__module__`` is a bogus home (a namedtuple made in a compiled module)."""


_Ledger = type("Ledger", (), {"__module__": "_frozen_importlib", "close": lambda self: None})


class Ledger(_Ledger):
    """A subclass of a private base whose ``__module__`` does not hold it: the base has no name a stub can write."""


class Swatch:
    """A mutable swatch that declares hashing off."""

    __hash__: typing.ClassVar[None] = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return self is other


class Deferred:
    """A task graph node that answers every attribute with a new node (dask's ``Delayed``)."""

    def __init__(self, parent: Deferred | None = None) -> None:
        self.parent = parent

    def __getattr__(self, name: str) -> Deferred:
        return Deferred(self)

    def __call__(self, *args: Any) -> Deferred:
        return Deferred(self)


def deferred(fn: Any) -> Deferred:
    """Replace a function with a graph node."""
    return Deferred()


@deferred
def render_later(scale: float) -> int:
    return int(scale)


class class_cached:
    """A class-level property that stores its result on the owner when read (pyparsing's unicode sets)."""

    def __init__(self, fn: Any) -> None:
        self.fn = fn

    def __get__(self, obj: Any, cls: type) -> Any:
        value = self.fn(cls)
        setattr(cls, "_cached_" + self.fn.__name__, value)
        return value


def _with_ranges(cls: type) -> type:
    """Attach attributes at runtime, some under names a stub cannot spell (numba's generated tests)."""
    import re

    for name, lo, hi in (("DIGITS", 48, 58), ("UPPER", 65, 91)):
        setattr(cls, name, range(lo, hi))
    cls.PATTERN = re.compile("[a-z]+")
    setattr(cls, "check_??_?", lambda self: None)
    return cls


@_with_ranges
class Charset:
    """Characters with runtime-attached ranges and a cached class property."""

    LIMIT = 3

    @class_cached
    def chars(cls) -> str:
        return "abc"


def first_node(nodes: "Rows[_T]" | None = None) -> None:
    """A quoted forward reference inside a ``|`` union (redis)."""


SPAN = 1 + 2 + 3 + 4 + 5 + 6 + 7 + 8 + 9 + 10 + 11 + 12 + 13 + 14 + 15 + 16 + 17 + 18 + 19 + 20 + 21 + 22 + 23 + 24 + 25 + 26 + 27 + 28 + 29 + 30 + 31 + 32 + 33 + 34 + 35 + 36 + 37 + 38 + 39 + 40


class _NativeLibrary(type(importlib)):
    """A foreign-function library module that resolves every C symbol when its namespace is read (cffi)."""

    @property
    def __dict__(self) -> dict[str, Any]:
        raise OSError("symbol 'GetPixelFormat' not found in library")


native = _NativeLibrary("native")


def _native(c_func: Any) -> Any:
    """Swap the Python definition for a C function with no readable signature (numpy's dispatchers)."""
    return lambda fn: c_func


@_native(max)
def largest(values: list[float], default: float | None = None) -> float:
    return 0.0


class Stats:
    """Methods swapped for C functions."""

    @staticmethod
    @_native(min)
    def smallest(values: list[float], default: float | None = None) -> float:
        return 0.0


def frozen_settings() -> types.MappingProxyType[str, int]:
    """A subscripted C type whose runtime name (``mappingproxy``) is not a builtin (aiohttp's cookies)."""
    return types.MappingProxyType({})


def _abc_meta() -> type:
    """A metaclass built inside a function, so no module name reaches it (pandas' ``ABCBase``)."""
    return type("ABCMeta_", (type,), {})


class ABCShape(metaclass=_abc_meta()):
    """A class whose metaclass a stub cannot name."""


ShapeLike: TypeAlias = "Circle | Shape"  # a quoted alias: its runtime value is only a string (pydantic-core)


class ShapeSpec(TypedDict):
    """Fields that name aliases keep the names instead of the expanded unions."""

    shape: ShapeLike
    rows: RowArgument[int]


class ExportSettings(TypedDict, total=True):
    """A TypedDict field written NotRequired[...] under postponed annotations (bokeh's DocJson)."""

    dpi: int
    background: NotRequired[str]


_registry: dict[str, object] = {}


def register(name: str, add=_registry.__setitem__) -> None:
    """A default that is a C method-wrapper (celery's ``requests.__setitem__``)."""


def _skip_when_abstract(cls):
    """Return a subclass built inside this function (tornado's ``abstract_base_test``): no stub can name it."""
    class Wrapper(cls):
        pass
    return Wrapper


@_skip_when_abstract
class RenderChecks:
    def check(self) -> bool:
        return True


class SvgChecks(RenderChecks):
    """Its runtime base is ``_skip_when_abstract.<locals>.Wrapper``; the stub names ``RenderChecks``."""


import datetime as _dt

Moment = _dt.datetime | _dt.date  # an untyped alias: the stub defines it before using it


def at(when: Moment) -> None:
    pass


class Clock:
    @property
    def zone(self) -> tzinfo:
        """The only use of ``tzinfo``, imported under ``TYPE_CHECKING``: the stub imports it."""
        raise NotImplementedError


def _with_helpers(base):
    """Build a class at run time under a name the module never binds (Django's ``from_queryset``)."""
    return type(f"{base.__name__}WithHelpers", (base,), {"helper": lambda self: 1})


class TimedExport(_with_helpers(Clock)):
    """Its runtime base is ``ClockWithHelpers``, which no module binds; the stub names ``Clock``."""


from .sinks import Sink


class BufferedSink(Sink):
    """Forwards to ``Sink.__init__``, whose ``Optional["TextSink"]`` was written in sinks.py: imported from there."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)


class _DottedNames(type):
    """Rewrites ``__qualname__`` to ``module.Name`` (celery's ``StepType``): the stub still writes ``Name``."""

    def __new__(mcs, name, bases, attrs):
        attrs["__qualname__"] = f"{attrs.get('__module__')}.{name}"
        return super().__new__(mcs, name, bases, attrs)


class Stage(metaclass=_DottedNames):
    pass


class FinalStage(Stage):
    pass


class Visitor:
    """Methods added from a set after the class is built (pandas' expr visitor): the stub order must not vary."""

    def visit(self, node: object) -> None:
        pass


for _name in {"visit_Add", "visit_Sub", "visit_Mult", "visit_Div", "visit_Mod", "visit_Pow", "visit_BitAnd"}:
    setattr(Visitor, _name, lambda self, *args, **kwargs: None)


from .sinks import _SinkOptions


class BufferedOptions(_SinkOptions, total=False):
    """Inherits ``target`` from a private TypedDict in sinks.py: the stub imports ``TextSink`` from where it is."""

    size: int


class _compat:
    """A library's own deprecation helper (matplotlib's ``_api.deprecated``), not PEP 702's ``deprecated``."""

    @staticmethod
    def deprecated(since, alternative=None):
        return lambda fn: fn


@_compat.deprecated("3.8", alternative="render")
def draw_legacy(scene: str) -> None:
    pass




class Listing:
    """A member named ``list`` (shadowing the builtin) beside ``typing`` spellings in types, a default and a
    decorator argument (SQLAlchemy's ``Query.list``-style helpers)."""

    items: typing.List[int]

    def list(self) -> typing.List[str]:
        return []

    @_compat.deprecated("3.9", alternative=typing.Dict)
    def table(self, kind=typing.Dict, rows: typing.Optional[typing.Dict[str, int]] = None) -> typing.Dict[str, int]:
        return {}


class Shelf:
    """An outer member named ``list`` does not shadow the builtin inside a nested class (Python skips class scopes)."""

    def list(self) -> list[str]:
        return []

    class Row:
        def cells(self) -> list[int]:
            return []


class Tally:
    """A member named ``property`` hides the builtin in the class body a stub writes, though not at run time."""

    property: str
    classmethod: str

    def __init__(self) -> None:
        self.property = "total"
        self.classmethod = "sum"

    @property
    def total(self) -> int:
        return 0

    @classmethod
    def empty(cls) -> "Tally":
        return cls()
