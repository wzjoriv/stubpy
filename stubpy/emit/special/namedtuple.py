"""
NamedTuple stubs.
"""
from __future__ import annotations

import inspect
import typing

from stubpy.analysis.harvest.models import ClassInfo
from stubpy.emit.annotations import annotation_to_str, default_to_str
from stubpy.emit.annotations.source import member_text, written_annotation
from stubpy.emit.typetext import Binder, MemberKind, bind_written_name
from stubpy.state.context import StubContext

from .detect import inline_namedtuple_base

_NT_GENERATED: frozenset[str] = frozenset({
    "_make", "_asdict", "_replace", "_fields", "_field_defaults",
    "__getnewargs__", "__getnewargs_ex__", "__new__",
})


def generate_namedtuple_stub(cls: type, ctx: StubContext) -> str:
    """Return ``class Name(NamedTuple):`` with its fields, for a namedtuple a call made (``P = namedtuple(...)``);
    a class statement is written by the class stub, with these fields (:func:`namedtuple_field_lines`)."""
    generic = [b for b in cls.__dict__.get("__orig_bases__", ()) if getattr(b, "__origin__", None) is typing.Generic]
    extra = "".join(f", {annotation_to_str(b, ctx)}" for b in generic)
    if extra:
        Binder(ctx).record_import("Generic", "from typing import Generic", overwrite=False)
    lines = [f"class {cls.__name__}({bind_written_name('NamedTuple', ctx)}{extra}):"]
    return "\n".join(lines + (namedtuple_field_lines(cls, None, ctx) or ["    ..."]))


def namedtuple_field_lines(cls: type, info: ClassInfo | None, ctx: StubContext) -> list[str]:
    """``name: T`` (``= default``) for each field of namedtuple *cls*; ``Any`` where it has no annotation."""
    ann = getattr(cls, "__annotations__", {})
    defaults: dict = getattr(cls, "_field_defaults", {})
    lines = []
    for name in cls._fields:  # type: ignore[attr-defined]
        type_ann = ann.get(name, inspect.Parameter.empty)
        type_str = member_text(MemberKind.FIELD, cls, written_annotation(info, name), type_ann, ctx) \
            if type_ann is not inspect.Parameter.empty else ""
        type_str = type_str or bind_written_name("Any", ctx)
        default = f" = {default_to_str(defaults[name], ctx)}" if name in defaults else ""
        lines.append(f"    {name}: {type_str}{default}")
    return lines


def namedtuple_generated(cls: type) -> set[str]:
    """The members ``NamedTuple`` / ``namedtuple`` made for *cls* (its fields, ``_make``, ``__new__``), its inline
    ``namedtuple(...)`` base's included: the stub's ``NamedTuple`` base declares them."""
    names = set(_NT_GENERATED) | set(cls._fields)  # type: ignore[attr-defined]
    for owner in (cls, *(b for b in cls.__bases__ if inline_namedtuple_base(b))):
        names |= {n for n in vars(owner) if owner is not cls or not _written_in(cls, n)}
    return names


def _written_in(cls: type, name: str) -> bool:
    """Return ``True`` when member *name* comes from *cls*'s own module, not the namedtuple factory."""
    fn = cls.__dict__.get(name)
    fn = getattr(fn, "__func__", fn)
    return getattr(fn, "__module__", cls.__module__) == cls.__module__
