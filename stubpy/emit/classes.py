"""
Class stubs.
"""
from __future__ import annotations

import dataclasses
import enum
import functools
import sys
import textwrap
import types as _builtin_types
import typing
from typing import Any

from stubpy._names import hidden
from stubpy.analysis.harvest.models import ClassInfo
from stubpy.analysis.hints import is_ignored
from stubpy.analysis.replaced import replaced_by_instance
from stubpy.emit.typetext import Binder, MemberKind, bind_own_imports
from stubpy.resolve import get_own_annotations
from stubpy.state.context import StubContext

from ._members.ast_attributes import attribute_lines as ast_attribute_lines
from ._members.attrs import attrs_field_lines as static_attrs_fields
from ._members.attrs import attrs_init_lines as static_attrs_init
from ._members.class_branches import branched_names, live_branch_lines
from ._members.instance_attrs import declared_names, source_attribute_lines
from ._members.member_names import public_nested, stub_method_names
from ._members.names import bare_final_default, declarable
from ._presets.assignments import preset_assignment_lines
from ._presets.methods import preset_method_lines
from .annotations import annotation_to_str, render_default
from .annotations.source import aliased_text, signature_text
from .annotations.style import style_text
from .ast_only import emit_class_from_ast, emit_method_from_ast
from .decorators import decorator_base_name, stub_decorators
from .docstrings import make_docstring_body
from .methods import generate_method_stub
from .signature import generic_name, unique
from .special.attrs import attrs_field_lines
from .special.dataclass import emit_dataclass_annotations, synthesize_dataclass_init
from .special.detect import (
    dataclass_transform_decorator,
    is_attrs,
    is_dataclass,
    is_enum,
    is_namedtuple,
    is_type_check_only,
    is_typeddict,
)
from .special.namedtuple import generate_namedtuple_stub
from .special.typeddict import emit_typeddict_stub

_PLAIN_VALUE_TYPES: tuple[type, ...] = (int, float, complex, str, bytes, bool, list, dict, tuple, set, frozenset,
                                       range, bytearray, slice)
_AST_ONLY_CLASS_DECORATORS: frozenset[str] = frozenset({"final", "runtime_checkable", "deprecated"})


def _metaclass_keyword(cls: type, ctx: StubContext) -> list[str]:
    """Return ``["metaclass=M"]`` when *cls* declares a metaclass its bases do not already have."""
    meta = type(cls)
    if meta is type or any(isinstance(b, meta) for b in cls.__bases__ if b is not object):
        return []
    if is_enum(cls) or is_typeddict(cls) or is_namedtuple(cls) or not _reachable(meta):
        return []
    return [f"metaclass={annotation_to_str(meta, ctx)}"]


def _reachable(cls: type) -> bool:
    """True when *cls* is found at ``module.qualname``; a class built inside a function (pandas' ``ABCBase``
    metaclass, made by ``type(...)`` in a factory) has no name a stub can use."""
    obj: object = sys.modules.get(cls.__module__)
    for part in cls.__qualname__.split("."):
        obj = getattr(obj, part, None)
    return obj is cls


def _base_names(cls: type, ctx: StubContext, info: ClassInfo | None = None) -> list[str]:
    """Return the base-class strings, a metaclass keyword and the source's ``__init_subclass__`` keywords."""
    keywords = [b for b in info.bases if _is_class_keyword(b)] if info is not None else []
    for keyword in keywords:
        bind_own_imports(keyword.partition("=")[2], ctx)
    return _with_source_subscripts(_plain_base_names(cls, ctx), info, ctx) + _metaclass_keyword(cls, ctx) + keywords


def _with_source_subscripts(bases: list[str], info: ClassInfo | None, ctx: StubContext) -> list[str]:
    """*bases*, each unsubscripted one replaced by the source's subscripted spelling of the same base.

    A class can be generic only for type checkers (``TypedReturnsRows[Unpack[_Ts]]`` in the source, a
    plain class at runtime, or a ``Generic[T]`` base declared under ``if TYPE_CHECKING:``); the source
    keeps the type parameters the stub needs, so a ``Generic`` / ``Protocol`` base it declares is added.
    """
    if info is None:
        return bases
    written = {}
    for text in info.bases:
        head, bracket, _ = text.partition("[")
        if bracket and not _is_class_keyword(text):
            written.setdefault(head.rpartition(".")[2], text)
    out = []
    for base in bases:
        head = base.partition("[")[0].rpartition(".")[2]
        source = written.get(head) if "[" not in base else None
        if source is None and head in ("Generic", "Protocol") and head in written and ctx.module_namespace:
            source = aliased_text(written[head], ctx.module_namespace, ctx)
        out.append(style_text(source, ctx) or source if source else base)
    heads = {b.partition("[")[0].rpartition(".")[2] for b in out}
    for head, text in written.items():
        if head in ("Generic", "Protocol") and head not in heads:
            out.append(style_text(text, ctx) or text)
    return out


def _is_class_keyword(base: str) -> bool:
    """Return ``True`` for a ``name=value`` class keyword other than ``metaclass``."""
    head = base.partition("=")[0]
    return head.isidentifier() and head != "metaclass" and "=" in base


def _unnameable_base(base: type, cls: type, ctx: StubContext) -> bool:
    """True when no stub can name *base*: built inside another function (tornado's ``abstract_base_test``), or
    built at run time under a name its module does not bind (Django's ``BaseManager.from_queryset``).

    A base built in the same function as *cls*, or bound to some name in the module being stubbed, is nameable.
    """
    qualname = getattr(base, "__qualname__", "")
    if not isinstance(qualname, str):
        return False
    if "<locals>" in qualname:
        return qualname.rpartition("<locals>")[0] != str(getattr(cls, "__qualname__", "")).rpartition("<locals>")[0]
    if any(v is base for v in list(ctx.module_namespace.values())):
        return False
    module = sys.modules.get(getattr(base, "__module__", None) or "")
    if module is None:
        return False
    found: Any = module
    for part in qualname.split("."):
        found = getattr(found, part, None)
    return found is None  # bound to something else (a decorator's replacement): the stub still defines the name


def _plain_base_names(cls: type, ctx: StubContext) -> list[str]:
    """Return the base-class strings, preferring the class's own ``__orig_bases__`` to keep subscripts."""
    orig_bases = cls.__dict__.get("__orig_bases__")
    bases: list[str] = []
    if orig_bases:
        typed_dict = getattr(typing, "TypedDict", None)
        for b in orig_bases:
            if b is object:
                continue
            if b is typed_dict:
                bases.append(bind_own_imports("TypedDict", ctx))
                continue
            b_str = annotation_to_str(b, ctx)
            if b_str and b_str not in ("object", ""):
                bases.append(b_str)
        return bases
    for b in cls.__bases__:
        if b is object:
            continue
        if b is tuple and is_namedtuple(cls):
            bases.append(bind_own_imports("NamedTuple", ctx))
            continue
        text = annotation_to_str(b, ctx)
        if _unnameable_base(b, cls, ctx):
            bases.extend(n for n in _plain_base_names(b, ctx) if n not in bases)
        elif text == cls.__name__ and b is not cls:
            bases.extend(_plain_base_names(b, ctx))
        else:
            bases.append(text)
    return bases


def class_ast_info(cls: type, ctx: StubContext) -> ClassInfo | None:
    """Return the AST metadata of a class, nested classes included.

    Parameters
    ----------
    cls : type
        The class; its ``__qualname__`` is walked through nested classes.
    ctx : StubContext
        The current run context.

    Returns
    -------
    ClassInfo or None
        The class's info from the symbol table, or ``None`` when there is none.

    Examples
    --------
    >>> class Point: ...
    >>> class_ast_info(Point, StubContext()) is None
    True
    """
    table = ctx.symbol_table
    if table is None:
        return None
    parts = getattr(cls, "__qualname__", cls.__name__).split(".")
    sym = table.get_class(parts[0])
    info = sym.ast_info if sym is not None else None
    for part in parts[1:]:
        if info is None:
            return None
        info = next((c for c in info.classes if c.name == part), None)
    return info


_DATACLASS_DEFAULTS = {"init": True, "repr": True, "eq": True, "order": False, "unsafe_hash": False,
                       "frozen": False, "match_args": True, "kw_only": False, "slots": False}


def _dataclass_call(cls: type) -> str:
    """``dataclass`` or ``dataclass(frozen=True, ...)`` from the class's own parameters (no source decorator)."""
    params = getattr(cls, "__dataclass_params__", None)
    items = [f"{name}={getattr(params, name)!r}" for name, default in _DATACLASS_DEFAULTS.items()
             if hasattr(params, name) and getattr(params, name) != default]
    return f"dataclass({', '.join(items)})" if items else "dataclass"


def _class_decorators(cls: type, info: ClassInfo | None, ctx: StubContext) -> list[str]:
    """Return the decorator lines of a live class: runtime-detected ones plus allowed source ones."""
    source = stub_decorators(info.decorators) if info is not None else []
    lines: list[str] = []
    if is_type_check_only(cls):
        lines.append("@type_check_only")
    dct_dec = dataclass_transform_decorator(cls, ctx)
    if dct_dec:
        lines.append(dct_dec)
    if is_dataclass(cls):
        lines.append("@" + next((d for d in source if decorator_base_name(d) == "dataclass"), _dataclass_call(cls)))
    for dec in source:
        if decorator_base_name(dec) in _AST_ONLY_CLASS_DECORATORS and f"@{dec}" not in lines:
            lines.append(f"@{dec}")
    return [bind_own_imports(line, ctx) for line in lines]


def _annotated_in_bases(cls: type, name: str) -> bool:
    return any(name in get_own_annotations(base) for base in cls.__mro__[1:])


def _attribute_annotation(cls: type, name: str, ann: Any, info: ClassInfo | None, ctx: StubContext) -> str:
    """Render a class attribute's annotation: the source text when its names bind, else the runtime *ann*."""
    raw = next((a.annotation_str for a in info.attributes if a.name == name), None) if info is not None else None
    if cls.__module__ == ctx.module_name:
        namespace = ctx.module_namespace
    else:
        namespace = getattr(sys.modules.get(cls.__module__), "__dict__", None)
    home = namespace if isinstance(namespace, dict) and ctx.module_namespace else None
    return signature_text(MemberKind.ATTRIBUTE, raw, home, ctx, runtime=ann) or annotation_to_str(ann, ctx)


def _attribute_lines(cls: type, own_annotations: dict, ctx: StubContext, info: ClassInfo | None,
                     skip: set[str]) -> list[str]:
    """Return ``name: type`` lines for unannotated plain-valued class attributes, and ``__hash__ = None``.

    Instance values are kept when the body assigned them or when the class gained them at runtime
    (``setattr`` in a decorator or after the class).

    A dataclass's ``__hash__ = None`` is only kept when the source wrote it.
    """
    lines: list[str] = []
    assigned = {a.name for a in info.attributes if a.annotation_str is None} if info is not None else set()
    written = _source_names(info)
    decorated = {m.name: m for m in info.methods if m.decorators} if info is not None else {}
    for name, value in list(cls.__dict__.items()):
        if name == "__hash__" and value is None:
            if not is_dataclass(cls) or (info is not None and any(a.name == "__hash__" for a in info.attributes)):
                lines.append(f"    __hash__: {bind_own_imports('ClassVar', ctx)}[None]  # type: ignore[assignment]")
            continue
        if name in own_annotations or name in skip or name.startswith("__"):
            continue
        if hidden(name, ctx.config):
            continue
        if _annotated_in_bases(cls, name) or not declarable(name):
            continue
        if type(value) in _PLAIN_VALUE_TYPES:
            lines.append(f"    {name}: {type(value).__name__}")
        elif (name in assigned or (info is not None and name not in written)) and _is_instance_value(value):
            lines.append(f"    {name}: {annotation_to_str(type(value), ctx)}")
        elif name in decorated and replaced_by_instance(value) and "<" not in type(value).__qualname__:
            preset = preset_method_lines(cls, value, decorated[name], ctx)
            lines.extend(preset if preset is not None else [f"    {name}: {_replacement_type(cls, value, ctx)}"])
    return lines


def _replacement_type(cls: type, value: object, ctx: StubContext) -> str:
    """The declared type of a method a decorator replaced: its class, or ``Incomplete`` for another module's private class.

    A private class from elsewhere has no name the stub can import (sqlalchemy declares its descriptor as
    ``property`` for type checkers and binds the real class only at runtime).
    """
    kind = type(value)
    if kind.__module__ != cls.__module__ and kind.__name__.startswith("_"):
        Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
        return "Incomplete"
    return annotation_to_str(kind, ctx)


def _source_names(info: ClassInfo | None) -> set[str]:
    """Every name the class body binds; a value outside this set was set on the class at runtime."""
    if info is None:
        return set()
    groups = (info.attributes, info.methods, info.classes, info.instance_attributes)
    return {item.name for group in groups for item in group}


def _is_instance_value(value: object) -> bool:
    """True for an instance of a non-builtin class that is not a function, class, module or method wrapper.

    Only ``type(value)`` is consulted: ``isinstance`` reads ``__class__``, which lazy proxies (Django's
    ``LazyObject``) answer by setting themselves up.
    """
    kind = type(value)
    if "<" in kind.__qualname__ or any(hasattr(kind, d) for d in ("__get__", "__set__", "__delete__")):
        return False
    return kind.__module__ != "builtins" and not issubclass(kind, (
        type, _builtin_types.ModuleType, _builtin_types.FunctionType, staticmethod, classmethod, property,
        functools.partial))


_TYPED_ENUM_BASES = frozenset({"IntEnum", "StrEnum", "IntFlag", "ReprEnum"})


def _mixin_enum_new(cls: type, ctx: StubContext) -> list[str]:
    """``def __new__(cls, value: str) -> Self`` for an enum mixing in a builtin type (``class Kind(str, Enum)``).

    Without it the stub's ``__new__`` is the mixin's (``str(object=...)``), which disagrees with the enum's
    ``__new__(cls, value)``; typeshed declares the same for ``StrEnum`` / ``IntEnum``, so those are skipped.
    """
    own_new = cls.__dict__.get("__new__")
    defined = own_new is not None and own_new is not getattr(enum.Enum, "__new__", None)  # enum sets Enum.__new__
    if defined or any(b.__name__ in _TYPED_ENUM_BASES for b in cls.__mro__[1:]):
        return []
    mixin = next((b for b in cls.__mro__[1:] if b.__module__ == "builtins" and b is not object), None)
    if mixin is None:
        return []
    Binder(ctx).record_import("Self", "from typing_extensions import Self", overwrite=False)
    return [f"    def __new__(cls, value: {mixin.__name__}) -> Self: ..."]


def _enum_member_lines(cls: type, ctx: StubContext) -> list[str]:
    """Return ``NAME = value`` per enum member and ``ALIAS = NAME`` per alias."""
    lines: list[str] = []
    for name, member in cls.__members__.items():
        if member.name != name and isinstance(member.name, str):
            lines.append(f"    {name} = {member.name}")
        else:
            lines.append(f"    {name} = {render_default(member._value_, ctx)}")
    return lines


def _method_stubs(cls: type, info: ClassInfo | None, is_dc: bool, ctx: StubContext, skip: set[str]) -> list[str]:
    """Return the stubs of the nested classes and methods, overloads taken from the source; *skip* names are left out."""
    stubs = [
        textwrap.indent(generate_class_stub(c, ctx), "    ") for c in public_nested(cls, info, ctx)
        if c.__name__ not in skip
    ]
    overloads: dict[str, list] = {}
    for m in info.methods if info is not None else []:
        if m.is_overload:
            overloads.setdefault(m.name, []).append(m)

    method_names = [n for n in stub_method_names(cls, info, is_dc or is_attrs(cls), ctx)
                    if n not in skip and declarable(n)]
    if is_attrs(cls) and "__init__" in cls.__dict__ and "__init__" not in method_names + list(skip):
        method_names.insert(0, "__init__")
    init_from_source = info is not None and any(m.name == "__init__" for m in info.methods)
    if is_attrs(cls) and info is not None and not init_from_source and "__init__" in method_names:
        source_init = static_attrs_init(info, ctx, "    ")
        if source_init:
            stubs.append("\n".join(source_init))
            method_names = [m for m in method_names if m != "__init__"]
    if is_dc and not init_from_source and getattr(cls, "__dataclass_params__", None) is not None:
        if cls.__dataclass_params__.init:  # type: ignore[attr-defined]
            stubs.append(synthesize_dataclass_init(cls, ctx))
        method_names = [m for m in method_names if m != "__init__"]
    for mn in method_names:
        if mn in overloads:
            if is_ignored(cls.__dict__.get(mn)) or any(v.hint_ignore for v in overloads[mn]):
                continue
            variants = unique([tuple(emit_method_from_ast(variant, ctx)) for variant in overloads[mn]])
            stubs.append("\n".join(line for variant in variants for line in variant))
            continue
        stub = generate_method_stub(cls, mn, ctx, class_info=info)
        if stub:
            stubs.append(stub)
    done = set(method_names) | set(skip) | set(vars(cls))
    for base in _unnameable_ancestors(cls, ctx):  # their members exist on cls but no stub can show the base
        for mn in stub_method_names(base, None, False, ctx):
            if mn in done or not declarable(mn):
                continue
            done.add(mn)
            stub = generate_method_stub(base, mn, ctx)
            if stub:
                stubs.append(stub)
    return stubs


def _unnameable_ancestors(cls: type, ctx: StubContext) -> list[type]:
    """The bases the stub replaces by their ancestors (Django's ``BaseManager.from_queryset(QuerySet)``), nearest
    first; each holds members that would otherwise vanish from the stub."""
    found: list[type] = []
    pending = list(cls.__bases__)
    while pending:
        base = pending.pop(0)
        if base is object or base in found or not _unnameable_base(base, cls, ctx):
            continue
        found.append(base)
        pending.extend(base.__bases__)
    return found


def generate_class_stub(cls: type, ctx: StubContext) -> str:
    """Generate the full stub block for a live class.

    TypedDicts, NamedTuples and dataclasses get dedicated handling; enum
    members are listed; stub-relevant decorators are re-emitted; generic
    bases keep their subscripts; nested classes are emitted in place.

    Parameters
    ----------
    cls : type
        The class to stub.
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        The class stub, without a trailing newline.

    Examples
    --------
    >>> class Point:
    ...     x: float
    ...     def __init__(self, x: float) -> None: ...
    >>> print(generate_class_stub(Point, StubContext()))
    class Point:
        x: float
    <BLANKLINE>
        def __init__(self, x: float) -> None: ...
    """
    if is_typeddict(cls):
        return emit_typeddict_stub(cls, ctx)
    if is_namedtuple(cls):
        return generate_namedtuple_stub(cls, ctx)

    info = class_ast_info(cls, ctx)
    is_dc = is_dataclass(cls)
    include_docs = getattr(ctx.config, "include_docstrings", False)

    lines = _class_decorators(cls, info, ctx)
    bases = _base_names(cls, ctx, info)
    if info is not None and info.type_params:
        bases = [b for b in bases if not b.startswith("Generic[")]
    base_str = f"({', '.join(bases)})" if bases else ""
    lines.append(f"class {generic_name(cls.__name__, info)}{base_str}:")

    own_annotations: dict = get_own_annotations(cls)
    skip = branched_names(info)
    field_lines: list[str] = []
    if is_enum(cls):
        field_lines.extend(_enum_member_lines(cls, ctx))
        field_lines.extend(_mixin_enum_new(cls, ctx))
    if is_dc:
        emit_dataclass_annotations(own_annotations, ctx, field_lines, cls=cls)
    else:
        members = set(getattr(cls, "__members__", {})) if is_enum(cls) else set()  # already written as NAME = value
        for attr_name, ann in own_annotations.items():
            if attr_name in skip or attr_name in members or (
                attr_name.startswith("_") and not attr_name.startswith("__") and not ctx.config.include_private
            ):
                continue
            text = _attribute_annotation(cls, attr_name, ann, info, ctx)
            value = next((a.value_repr for a in info.attributes if a.name == attr_name), None) if info else None
            field_lines.append(f"    {attr_name}: {text}{bare_final_default(text, value)}")
    if is_attrs(cls):
        field_lines.extend(_typed_attrs_fields(attrs_field_lines(cls, set(own_annotations) | skip, ctx), info, ctx))
    presets: dict[str, list[str]] = {}
    if not is_enum(cls):
        field_lines.extend(_attribute_lines(cls, own_annotations, ctx, info, skip))
        declared = declared_names(field_lines, info) | set(own_annotations)
        presets = preset_assignment_lines(info, declared, ctx)
        field_lines.extend(source_attribute_lines(info, declared | set(presets), ctx))
        field_lines.extend(line for lines in presets.values() for line in lines)

    if include_docs:
        cls_doc_body = make_docstring_body(cls, "    ")
        if cls_doc_body != "...":
            lines.append(f"    {cls_doc_body}")

    fields = {line.strip().split(":", 1)[0] for line in field_lines if ":" in line and not line.strip().startswith("@")}
    skip = skip | set(presets)  # written from source, overloads included; the runtime sees the bound target
    method_stubs = _method_stubs(cls, info, is_dc, ctx, skip | {n for n in fields if _is_property(cls, n)})
    if info is not None and not is_enum(cls):
        extra_fields, extra_methods = _declared_only(cls, info, fields | skip | set(own_annotations), ctx)
        field_lines.extend(extra_fields)
        method_stubs.extend(extra_methods)
    lines.extend(field_lines)
    if field_lines and method_stubs:
        lines.append("")
    lines.extend(method_stubs)
    blocks = live_branch_lines(cls, info, ctx)
    if blocks and (field_lines or method_stubs):
        lines.append("")
    lines.extend(blocks)

    if not field_lines and not method_stubs and not blocks and not (include_docs and _has_doc(cls)):
        lines.append("    ...")
    return "\n".join(lines)


def _declared_only(cls: type, info: ClassInfo, taken: set[str], ctx: StubContext) -> tuple[list[str], list[str]]:
    """Members the class source declares that do not exist at run time (``if TYPE_CHECKING:`` in the class body):
    annotations and assignments as field lines, nested classes and methods as stubs, written as source-only mode
    writes them."""
    runtime = set(vars(cls))
    names = {a.name for a in info.attributes if a.name not in runtime and a.name not in taken}
    declared = dataclasses.replace(info, attributes=[a for a in info.attributes if a.name in names])
    fields = ast_attribute_lines(declared, ctx, "    ") if names else []
    methods: list[str] = []
    seen: set[str] = set()
    for nested in info.classes:  # ``class Inner:`` under TYPE_CHECKING in the class body
        if nested.name in runtime or nested.name in taken or nested.hint_ignore or hidden(nested.name, ctx.config):
            continue
        methods.append(emit_class_from_ast(nested, ctx, indent="    "))
    for m in info.methods:
        if m.name in runtime or m.name in taken or m.name in seen or hidden(m.name, ctx.config):
            continue
        group = [v for v in info.methods if v.name == m.name and v.is_overload] or [m]
        seen.add(m.name)
        methods.append("\n".join(line for variant in group for line in emit_method_from_ast(variant, ctx)))
    return fields, methods


def _is_property(cls: type, name: str) -> bool:
    """True when *name* on *cls* is a property-like descriptor (stubbed by its field line instead)."""
    raw = cls.__dict__.get(name)
    kind = type(raw)
    return issubclass(kind, property) or (raw is not None and not callable(raw) and hasattr(kind, "__get__"))


def _has_doc(cls: type) -> bool:
    doc = getattr(cls, "__doc__", None)
    return bool(doc and doc.strip())


def _typed_attrs_fields(lines: list[str], info: Any, ctx: StubContext) -> list[str]:
    """Fill the ``Any`` of runtime ``attrs`` field lines with the type the source harvest infers."""
    if info is None:
        return lines
    inferred = dict(line.strip().split(": ", 1) for line in static_attrs_fields(info, ctx, "    ", set()) if ": " in line)
    out = []
    for line in lines:
        name, _, text = line.strip().partition(": ")
        better = inferred.get(name)
        out.append(f"    {name}: {better}" if text == "Any" and better and better != "Any" else line)
    return out
