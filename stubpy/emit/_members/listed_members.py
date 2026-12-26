"""
Which members of a live class a stub lists: methods, nested classes, minus synthesized ones.
"""
from __future__ import annotations

import functools
import inspect
import re
import types

from stubpy._names import is_private_name
from stubpy.analysis.harvest.models import ClassInfo
from stubpy.analysis.hints import is_ignored
from stubpy.emit._constants import DATACLASS_GENERATED_METHODS
from stubpy.state.context import StubContext

from ..special.detect import is_enum
from ..special.enum import public_enum_methods
from ..typetext import bind_written_name, hidden_member
from .base_declarations import declared_in_bases
from .method_lookup import descriptor_function, methods_defined_on

#: Class-body assignments whose value is a method (an alias such as ``__call__ = apply``), not a callable field
_METHOD_VALUES = (types.FunctionType, staticmethod, classmethod, property, functools.cached_property)


def _is_synthesized(cls: type, name: str) -> bool:
    """Return ``True`` when method *name* was generated at runtime rather than written in source."""
    fn = cls.__dict__.get(name)
    code = getattr(getattr(fn, "__func__", fn), "__code__", None)
    return code is None or code.co_filename.startswith("<")


def _injected(cls: type, name: str) -> bool:
    """True when a metaclass set *name* on *cls* (no class body defines it) and a base declares it."""
    value = cls.__dict__.get(name)
    fn = getattr(value, "fget", None) or getattr(value, "__func__", value)
    return not getattr(fn, "__qualname__", "").startswith(f"{cls.__qualname__}.") and declared_in_bases(
        cls, name, runtime_only=True)


def stub_method_names(cls: type, info: ClassInfo | None, is_dc: bool, ctx: StubContext) -> list[str]:
    """Return the methods to stub, dropping private ones, generated dataclass methods and enum internals.

    Members of an in-place build the source body does not bind (Cython's ``__reduce_cython__``) are dropped too,
    and so is a member a metaclass sets on a class without class decorators when a base declares it.
    """
    names = [
        n for n in methods_defined_on(cls)
        if not (is_private_name(n) and hidden_member(n, ctx)) and not _typing_synthesized(cls, n)
    ]
    source_names = {m.name for m in info.methods} if info is not None else None
    if info is not None and source_names is not None:  # added at run time (pandas setattrs from a set): sorted
        written = source_names | {a.name for a in info.attributes}  # aliases keep their place in the body
        names = [n for n in names if n in written] + ([] if ctx.from_build else sorted(n for n in names if n not in written))
        if not (info.decorators or is_dc):
            names = [n for n in names if n in written or not _injected(cls, n)]
    if info is not None:
        assigned = {a.name for a in info.attributes} - source_names
        declared = {a.name for a in info.attributes if a.declares_only}
        names = [n for n in names if n not in declared and (  # ``if TYPE_CHECKING: filter: _Settable``
            n not in assigned or descriptor_function(cls, n) is not None
            or isinstance(cls.__dict__.get(n), _METHOD_VALUES))]  # center = property(...), __call__ = apply
    if is_dc:
        names = [
            n for n in names
            if n not in DATACLASS_GENERATED_METHODS
            or (source_names is not None and n in source_names)
            or (source_names is None and not _is_synthesized(cls, n))
        ]
    if is_enum(cls):
        names = [
            n for n in public_enum_methods(names)
            if (n in source_names if source_names is not None else _defined_by(cls, n))
        ]
    if "__init__" not in names and "__init__" not in vars(cls) and isinstance(
            vars(cls).get("__signature__"), inspect.Signature):
        names.insert(0, "__init__")
    return names


def _typing_synthesized(cls: type, name: str) -> bool:
    """Return ``True`` for methods ``typing`` adds to a class, such as a ``Protocol``'s placeholder ``__init__``."""
    fn = cls.__dict__.get(name)
    fn = getattr(fn, "__func__", fn)
    if getattr(fn, "__name__", None) == "_overload_dummy":
        return False  # overloads without an implementation (a Protocol's __call__): declared, not synthesized
    return getattr(fn, "__module__", None) in ("typing", "typing_extensions") and cls.__module__ not in (
        "typing", "typing_extensions",
    )


def _defined_by(cls: type, name: str) -> bool:
    """Return ``True`` when ``cls.__dict__[name]`` was written in *cls*'s own module."""
    fn = cls.__dict__.get(name)
    fn = getattr(fn, "__func__", fn)
    return name not in ("__new__", "__init__") and getattr(fn, "__module__", None) == cls.__module__


def _nested_classes(cls: type) -> list[type]:
    """Return the classes defined in *cls*'s body."""
    prefix = f"{cls.__qualname__}."
    return [
        v for k, v in cls.__dict__.items()
        if issubclass(type(v), type) and getattr(v, "__qualname__", "") == prefix + v.__name__ and k == v.__name__
    ]


def nested_aliases(cls: type, ctx: StubContext) -> list[str]:
    """``Alias: TypeAlias = Inner`` for each other name *cls*'s body binds one of its own nested classes to (``BMP =
    BasicMultilingualPlane``); the class itself is written once, under its name."""
    prefix = f"{cls.__qualname__}."
    return [
        f"{k}: {bind_written_name('TypeAlias', ctx)} = {v.__name__}" for k, v in cls.__dict__.items()
        if issubclass(type(v), type) and getattr(v, "__qualname__", "") == prefix + v.__name__ and k != v.__name__
        and k.isidentifier() and (ctx.config.include_private or not is_private_name(k))
    ]


def public_nested(cls: type, info: ClassInfo | None, ctx: StubContext) -> list[type]:
    ignored = {c.name for c in info.classes if c.hint_ignore} if info is not None else set()
    used = used_nested(info)
    return [
        c for c in _nested_classes(cls)
        if (ctx.config.include_private or not is_private_name(c.__name__) or c.__name__ in used)
        and c.__name__ not in ignored and not is_ignored(c)
    ]


def used_nested(info: ClassInfo | None) -> set[str]:
    """The nested classes of *info* its own annotations and bases name (``packrat_cache: _CacheType``): kept even
    when private, since the stub names them."""
    if info is None or not info.classes:
        return set()
    texts = [a.annotation_str for a in [*info.attributes, *info.instance_attributes] if a.annotation_str]
    for m in info.methods:
        texts += [*m.raw_arg_annotations.values(), m.raw_return_annotation or ""]
    texts += [b for c in info.classes for b in c.bases]
    words = set(_WORD.findall(" ".join(texts)))
    return {c.name for c in info.classes if c.name in words}


_WORD = re.compile(r"[A-Za-z_]\w*")
