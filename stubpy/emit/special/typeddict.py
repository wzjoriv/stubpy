"""
TypedDict stubs.
"""
from __future__ import annotations

import re
import sys
import typing
from typing import Any

from stubpy.emit.annotations import annotation_to_str
from stubpy.emit.annotations.source import aliased_text
from stubpy.emit.typetext import Binder, bind_own_imports
from stubpy.resolve import get_own_annotations
from stubpy.state.context import StubContext

from .._members.names import declarable
from ..typetext import bind_written_in

_QUALIFIERS = ("Required", "NotRequired", "ReadOnly")
_TEXT_RE = re.compile(r"^\s*(?:typing(?:_extensions)?\.)?(Required|NotRequired|ReadOnly)\s*\[(.*)\]\s*$", re.S)


def _qualifier_name(hint: Any) -> str | None:
    origin = typing.get_origin(hint)
    name = getattr(origin, "_name", None) or getattr(origin, "__name__", None)
    return name if name in _QUALIFIERS else None


def _raw_qualifiers(raw: Any) -> set[str]:
    """Return the field qualifiers written in a raw annotation, as an object or as source text."""
    found: set[str] = set()
    if isinstance(raw, typing.ForwardRef):
        raw = raw.__forward_arg__
    while True:
        if isinstance(raw, str):
            match = _TEXT_RE.match(raw)
            if not match:
                return found
            found.add(match.group(1))
            raw = match.group(2)
            continue
        name = _qualifier_name(raw)
        if name is None:
            return found
        found.add(name)
        raw = typing.get_args(raw)[0]


def _strip_qualifiers(hint: Any) -> Any:
    while _qualifier_name(hint) is not None:
        hint = typing.get_args(hint)[0]
    return hint


def _qualified(text: str, qualifiers: list[str]) -> str:
    """*text* wrapped in each of *qualifiers*, skipping one it already carries (``NotRequired[str]`` read back
    as a string when the qualifier is imported only for type checkers)."""
    present = set(re.findall(r"(?:^|\[)(?:typing(?:_extensions)?\.)?(Required|NotRequired|ReadOnly)\[", text))
    for name in reversed(qualifiers):
        if name not in present:
            text = f"{name}[{text}]"
    return text


_QUALIFIED = re.compile(r"(?:typing(?:_extensions)?\.)?(?:Required|NotRequired|ReadOnly)\[")


def _written(cls: type, name: str, info: Any, ctx: StubContext) -> str | None:
    """The field's annotation as the source wrote it, alias names kept (``schema: Required[CoreSchema]``), when
    those names resolve; ``None`` otherwise.

    Rendering the evaluated type expands a union alias into every field, which bloats the stub and makes type
    checkers slow on large recursive schemas (pydantic-core's ``CoreSchema``).
    """
    raw = next((a.annotation_str for a in info.attributes if a.name == name), None) if info is not None else None
    if not raw or not ctx.module_namespace:
        return None
    module = sys.modules.get(cls.__module__)
    namespace = ctx.module_namespace if cls.__module__ == ctx.module_name else getattr(module, "__dict__", None)
    return aliased_text(raw, namespace, ctx) if isinstance(namespace, dict) else None


def _generic_base(cls: type, ctx: StubContext) -> str:
    """``, Generic[T, ...]`` for a generic TypedDict, from the source class the fields come from when it has one.

    click declares ``class ChoiceInfoDict(Base, t.Generic[_ValueT_co])`` under ``TYPE_CHECKING`` and a plain
    class at runtime; the fields follow the ``TYPE_CHECKING`` text, so the header must too.
    """
    from ..classes import class_ast_info

    info = class_ast_info(cls, ctx)
    written = next((b for b in info.bases if b.split("[")[0].split(".")[-1] == "Generic"), None) if info else None
    if written is not None:
        params = written[written.index("[") + 1:-1]
    else:
        names = [getattr(p, "__name__", None) for p in getattr(cls, "__parameters__", ())]
        params = ", ".join(n for n in names if isinstance(n, str))
    if not params:
        return ""
    Binder(ctx).record_import("Generic", "from typing import Generic", overwrite=False)
    return f", Generic[{params}]"


def _declaring(cls: type, name: str, info: Any = None) -> type:
    """The TypedDict in *cls*'s bases that declares field *name* (TypedDict bases are not in the MRO).

    Bases come from ``__orig_bases__`` (Python 3.12+), else from the bases the source writes (*info*).
    """
    bases = list(getattr(cls, "__orig_bases__", ()))
    if not bases and info is not None:
        namespace = vars(sys.modules[cls.__module__]) if cls.__module__ in sys.modules else {}
        bases = [namespace.get(b.split("[")[0].strip()) for b in info.bases]
    for base in bases:
        base = getattr(base, "__origin__", base)
        if isinstance(base, type) and base is not cls and name in (getattr(base, "__annotations__", None) or {}):
            return _declaring(base, name)
    return cls


def emit_typeddict_stub(cls: type, ctx: StubContext) -> str:
    """Return ``class Name(TypedDict[, total=False]):`` with one line per field.

    Fields whose requiredness differs from the class's ``total`` are written
    ``Required[...]`` / ``NotRequired[...]``, and read-only ones ``ReadOnly[...]``. A key
    that is not an identifier (``"max dims"``) needs the functional form
    ``Name = TypedDict("Name", {...})``, which is written instead.
    """
    total = getattr(cls, "__total__", True)
    suffix = ", total=False" if not total else ""
    fields: list[tuple[str, str]] = []
    lines = [f"class {cls.__name__}(TypedDict{_generic_base(cls, ctx)}{suffix}):"]
    bind_own_imports("TypedDict", ctx)

    raw = get_own_annotations(cls)
    try:
        ann = typing.get_type_hints(cls)
    except Exception:
        ann = raw
    if not ann:
        lines.append("    ...")
        return "\n".join(lines)

    from ..classes import class_ast_info

    info = class_ast_info(cls, ctx)
    required = getattr(cls, "__required_keys__", frozenset())
    optional = getattr(cls, "__optional_keys__", frozenset())
    readonly = getattr(cls, "__readonly_keys__", frozenset())
    for field_name, field_type in ann.items():
        explicit = _raw_qualifiers(raw.get(field_name))
        qualifiers: list[str] = []
        if "Required" in explicit or "NotRequired" in explicit:
            qualifiers.extend(q for q in ("Required", "NotRequired") if q in explicit)
        elif total and field_name in optional:
            qualifiers.append("NotRequired")
        elif not total and field_name in required:
            qualifiers.append("Required")
        if "ReadOnly" in explicit or field_name in readonly:
            qualifiers.append("ReadOnly")
        written = _written(cls, field_name, info, ctx)
        if written is not None and (explicit or not qualifiers or _QUALIFIED.match(written)):
            text = written
        else:
            text = _qualified(written or annotation_to_str(_strip_qualifiers(field_type), ctx), qualifiers)
        Binder(ctx).record_written(qualifiers)
        declaring = _declaring(cls, field_name, info)
        if text and declaring is not cls:  # an inherited field: its names were written in the base's module
            bind_written_in(text, declaring, ctx)
        elif text:
            bind_own_imports(text, ctx)
        fields.append((field_name, text or bind_own_imports("Any", ctx)))

    if all(declarable(name) for name, _ in fields):
        return "\n".join(lines + [f"    {name}: {text}" for name, text in fields])
    items = ", ".join(f"{name!r}: {text}" for name, text in fields)
    return f"{cls.__name__} = TypedDict({cls.__name__!r}, {{{items}}}{suffix})"
