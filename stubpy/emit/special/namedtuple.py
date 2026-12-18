"""
NamedTuple stubs.
"""
from __future__ import annotations

import inspect
import typing

from stubpy.emit.annotations import annotation_to_str, default_to_str
from stubpy.emit.annotations.source import member_text, written_annotation
from stubpy.emit.methods import generate_method_stub
from stubpy.emit.typetext import Binder, MemberKind, bind_written_name
from stubpy.state.context import StubContext

from .._members.method_lookup import methods_defined_on

_NT_GENERATED: frozenset[str] = frozenset({
    "_make", "_asdict", "_replace", "_fields", "_field_defaults",
    "__getnewargs__", "__getnewargs_ex__", "__new__",
})


def generate_namedtuple_stub(cls: type, ctx: StubContext) -> str:
    """Return ``class Name(NamedTuple):`` with its fields, then any user-defined methods."""
    generic = [b for b in cls.__dict__.get("__orig_bases__", ()) if getattr(b, "__origin__", None) is typing.Generic]
    extra = "".join(f", {annotation_to_str(b, ctx)}" for b in generic)
    if extra:
        Binder(ctx).record_import("Generic", "from typing import Generic", overwrite=False)
    lines: list[str] = [f"class {cls.__name__}({bind_written_name('NamedTuple', ctx)}{extra}):"]

    field_names: tuple[str, ...] = cls._fields  # type: ignore[attr-defined]
    ann = getattr(cls, "__annotations__", {})
    defaults: dict = getattr(cls, "_field_defaults", {})

    from ..classes import class_ast_info

    info = class_ast_info(cls, ctx) if cls.__module__ == ctx.module_name else None
    if not field_names:
        lines.append("    ...")
        return "\n".join(lines)

    for name in field_names:
        type_ann = ann.get(name, inspect.Parameter.empty)
        type_str = member_text(MemberKind.FIELD, cls, written_annotation(info, name), type_ann, ctx) \
            if type_ann is not inspect.Parameter.empty else ""
        type_str = type_str or bind_written_name("Any", ctx)
        if name in defaults:
            default_s = default_to_str(defaults[name], ctx)
            lines.append(f"    {name}: {type_str} = {default_s}")
        else:
            lines.append(f"    {name}: {type_str}")

    extra_method_names = [
        m for m in methods_defined_on(cls)
        if m not in _NT_GENERATED and m not in field_names and _written_in(cls, m)
    ]
    if extra_method_names:
        lines.append("")
        for mn in extra_method_names:
            stub = generate_method_stub(cls, mn, ctx)
            if stub:
                lines.append(stub)

    return "\n".join(lines)


def _written_in(cls: type, name: str) -> bool:
    """Return ``True`` when method *name* comes from *cls*'s own module, not the namedtuple factory."""
    fn = cls.__dict__.get(name)
    fn = getattr(fn, "__func__", fn)
    return getattr(fn, "__module__", cls.__module__) == cls.__module__
