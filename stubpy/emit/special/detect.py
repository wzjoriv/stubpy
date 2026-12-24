"""
Detection of class kinds that need dedicated stub handling.
"""
from __future__ import annotations

import enum
import inspect
import sys
from typing import Any

from stubpy.emit.annotations.defaults import ELLIPSIS, render_default
from stubpy.state.context import StubContext


def is_dataclass(cls: type) -> bool:
    """Return ``True`` when *cls* itself was decorated with ``@dataclass``.

    A plain subclass of a dataclass inherits ``__dataclass_fields__`` but is not one; decorating it in the stub
    would make it a new (non-frozen) dataclass.
    """
    return "__dataclass_fields__" in getattr(cls, "__dict__", {})


def is_attrs(cls: type) -> bool:
    """Return ``True`` when *cls* itself was decorated by ``attrs``."""
    return "__attrs_attrs__" in getattr(cls, "__dict__", {})


def is_namedtuple(cls: type) -> bool:
    """Return ``True`` when *cls* is a NamedTuple class itself, or derives from one no module names (``class
    P(namedtuple("P", "x y"))``); a class deriving from a named one (``class Box(_Fields, Points)``) is a plain
    class whose stub keeps its bases."""
    if not (isinstance(cls, type) and issubclass(cls, tuple) and hasattr(cls, "_fields") and hasattr(cls, "_asdict")):
        return False
    return _builds_fields(cls) or any(inline_namedtuple_base(b) for b in cls.__bases__)


def inline_namedtuple_base(base: type) -> bool:
    """True for a namedtuple class no module names, a base made inline by a ``namedtuple(...)`` call."""
    return _builds_fields(base) and not _named(base)


def _builds_fields(cls: type) -> bool:
    return "_fields" in getattr(cls, "__dict__", {})


def _named(cls: type) -> bool:
    """True when *cls*'s module binds it by its name (not a base made inline by a ``namedtuple(...)`` call)."""
    return getattr(sys.modules.get(getattr(cls, "__module__", "")), cls.__name__, None) is cls


def is_typeddict(cls: type) -> bool:
    """Return ``True`` when *cls* was created via ``TypedDict``."""
    return (
        isinstance(cls, type)
        and hasattr(cls, "__total__")
        and hasattr(cls, "__required_keys__")
        and hasattr(cls, "__optional_keys__")
    )


def is_enum(cls: type) -> bool:
    """Return ``True`` when *cls* is an :class:`~enum.Enum` subclass."""
    return isinstance(cls, type) and issubclass(cls, enum.Enum)


def is_protocol(cls: object) -> bool:
    """Return ``True`` when *cls* is a ``typing.Protocol`` class (not an explicit subclass of one).

    Read statically: a metaclass ``__getattr__`` may raise anything for a name the class lacks.

    Examples
    --------
    >>> from typing import Protocol
    >>> class Sized(Protocol):
    ...     def size(self) -> int: ...
    >>> class Box(Sized): ...
    >>> is_protocol(Sized), is_protocol(Box), is_protocol(int)
    (True, False, False)
    """
    return isinstance(cls, type) and inspect.getattr_static(cls, "_is_protocol", False) is True


def is_type_check_only(cls: type) -> bool:
    """Return ``True`` when *cls* is decorated with ``@typing.type_check_only``."""
    return bool(getattr(cls, "__type_check_only__", False))


def _transform_value(value: Any, ctx: StubContext | None) -> str | None:
    """Render one ``dataclass_transform`` argument; field specifiers become a tuple of names."""
    if isinstance(value, tuple):
        parts = [render_default(v, ctx) for v in value]
        if any(p == ELLIPSIS for p in parts):
            return None
        return "(" + ", ".join(parts) + ("," if len(parts) == 1 else "") + ")"
    text = render_default(value, ctx)
    return None if text == ELLIPSIS else text


_TRANSFORM_DEFAULTS: dict[str, object] = {
    "eq_default": True, "order_default": False, "kw_only_default": False, "frozen_default": False, "field_specifiers": (),
}


def dataclass_transform_decorator(cls: type, ctx: StubContext | None = None) -> str | None:
    """Return the ``@dataclass_transform(...)`` line for a PEP 681 transform class, else ``None``.

    Arguments that cannot be written as names in scope are left out. Only the marked class itself: a class
    whose metaclass is marked inherits the attribute, but decorating it would mark its subclasses instead.
    """
    params = vars(cls).get("__dataclass_transform__") if isinstance(cls, type) else None
    if not isinstance(params, dict):
        return None
    items = []
    for k, v in params.items():
        if k not in _TRANSFORM_DEFAULTS or v == _TRANSFORM_DEFAULTS[k]:
            continue  # a default PEP 681 already gives
        text = _transform_value(v, ctx)
        if text is not None:
            items.append(f"{k}={text}")
    return f"@dataclass_transform({', '.join(items)})"
