"""
Class stubs.
"""
from __future__ import annotations

import dataclasses
import textwrap
import types

from stubpy._names import hidden, is_private_name
from stubpy.analysis.harvest.models import ClassInfo
from stubpy.analysis.hints import is_ignored
from stubpy.emit.typetext import MemberKind, bind_written_name, class_scope, hidden_member
from stubpy.resolve import get_own_annotations
from stubpy.state.context import StubContext

from ._members.ast_attributes import attribute_lines as ast_attribute_lines
from ._members.ast_attributes import (
    disabled_hash_line,
    disables_hash,
    enum_member_source_lines,
    source_enum,
    with_type_ignores,
)
from ._members.attrs import attrs_init_lines as static_attrs_init
from ._members.bases import base_names, unnameable_ancestors
from ._members.class_attrs import (
    class_vars,
    enum_member_lines,
    live_attribute_lines,
    mixin_enum_new,
    stripped_annotations,
    typed_attrs_fields,
)
from ._members.class_branches import branched_names, live_branch_lines
from ._members.declarable_names import bare_final_default, declarable
from ._members.final_overrides import NO_VALUE as _NO_VALUE
from ._members.final_overrides import unfinal
from ._members.instance_attrs import declared_names, source_attribute_lines
from ._members.listed_members import nested_aliases, public_nested, stub_method_names
from ._members.transforms import transform_decorators, transformed
from ._presets.assignments import preset_assignment_lines
from .annotations.source import declared_type, member_text, written_annotation
from .ast_only import ast_member_names, emit_class_from_ast, emit_method_from_ast, method_aliases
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
    is_protocol,
    is_type_check_only,
    is_typeddict,
)
from .special.namedtuple import namedtuple_field_lines, namedtuple_generated
from .special.typeddict import emit_typeddict_stub

_AST_ONLY_CLASS_DECORATORS: frozenset[str] = frozenset({"final", "runtime_checkable", "deprecated"})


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
    lines += [f"@{dec}" for dec in transform_decorators(info, ctx) if f"@{dec}" not in lines]
    return [bind_written_name(line, ctx) for line in lines]


def _method_stubs(cls: type, info: ClassInfo | None, is_dc: bool, ctx: StubContext, skip: set[str]) -> list[str]:
    """Return the stubs of the nested classes and methods, overloads taken from the source; *skip* names are left out."""
    stubs = [
        textwrap.indent(generate_class_stub(c, ctx), "    ") for c in public_nested(cls, info, ctx)
        if c.__name__ not in skip
    ]
    stubs += [f"    {line}" for line in nested_aliases(cls, ctx) if line.partition(":")[0] not in skip]
    overloads: dict[str, list] = {}
    for m in info.methods if info is not None else []:
        if m.is_overload:
            overloads.setdefault(m.name, []).append(m)
    for alias in method_aliases(info, ctx) if info is not None else []:  # __call__ = register
        live = cls.__dict__.get(alias.name)
        if alias.is_overload and live is not None and getattr(live, "__name__", alias.name) != alias.name:
            overloads.setdefault(alias.name, []).append(alias)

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
    for base in unnameable_ancestors(cls, ctx):  # their members exist on cls but no stub can show the base
        for mn in stub_method_names(base, None, False, ctx):
            if mn in done or not declarable(mn):
                continue
            done.add(mn)
            stub = generate_method_stub(base, mn, ctx)
            if stub:
                stubs.append(stub)
    return stubs


def _inlined_fields(cls: type, taken: set[str], ctx: StubContext) -> list[str]:
    """Field lines of the bases no stub can name: their annotations and plain class values, which exist on *cls*."""
    lines: list[str] = []
    for base in unnameable_ancestors(cls, ctx):
        annotations = get_own_annotations(base)
        for name, ann in annotations.items():
            if name in taken or name in vars(cls) or not declarable(name) or (
                    is_private_name(name) and not ctx.config.include_private):
                continue
            taken.add(name)
            lines.append(f"    {name}: {declared_type(member_text(MemberKind.ATTRIBUTE, base, None, ann, ctx), ctx)}")
        found = live_attribute_lines(base, annotations, ctx, None, taken | set(vars(cls)))
        taken.update(line.strip().split(":", 1)[0] for line in found if ":" in line)
        lines.extend(found)
    return lines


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
    with class_scope(_member_names(cls, class_ast_info(cls, ctx)), ctx, _nested_names(cls), owner=cls.__qualname__):
        return _class_stub(cls, ctx)


def _nested_names(cls: type) -> dict[str, str]:
    """``{name: dotted name}`` of the classes *cls*'s body binds (``Ctx`` -> ``Renderer.Ctx``)."""
    qualname = getattr(cls, "__qualname__", "")
    if "<locals>" in qualname:
        return {}
    prefix = qualname + "."
    return {k: f"{qualname}.{v.__name__}" for k, v in vars(cls).items()
            if issubclass(type(v), type) and getattr(v, "__qualname__", "") == prefix + v.__name__}


def _member_names(cls: type, info: ClassInfo | None) -> set[str]:
    """The names *cls*'s body binds, nested classes excepted (a name there means the class)."""
    names = {n for n, v in vars(cls).items() if not issubclass(type(v), type)}  # never touches a lazy proxy | set(get_own_annotations(cls))
    return names | (ast_member_names(info) if info is not None else set())


def _class_stub(cls: type, ctx: StubContext) -> str:
    if is_typeddict(cls):
        return emit_typeddict_stub(cls, ctx)

    info = class_ast_info(cls, ctx)
    is_dc = is_dataclass(cls)
    include_docs = getattr(ctx.config, "include_docstrings", False)

    lines = _class_decorators(cls, info, ctx)
    bases = base_names(cls, ctx, info)
    if info is not None and info.type_params:
        bases = [b for b in bases if not b.startswith("Generic[")]
    base_str = f"({', '.join(bases)})" if bases else ""
    lines.append(f"class {generic_name(cls.__name__, info, ctx)}{base_str}:")

    own_annotations: dict = get_own_annotations(cls) or stripped_annotations(info)
    skip = branched_names(info)
    field_lines: list[str] = []
    if is_namedtuple(cls):
        field_lines.extend(namedtuple_field_lines(cls, info, ctx))
        skip = skip | namedtuple_generated(cls)
        own_annotations = {}
    if is_enum(cls):
        field_lines.extend(enum_member_lines(cls, ctx))
        field_lines.extend(mixin_enum_new(cls, ctx))
    elif info is not None and source_enum(info, ctx):  # an enum for type checkers only (``FastFlag = IntFlag``)
        written = enum_member_source_lines(info, "    ")
        field_lines.extend(written)
        skip = skip | {line.strip().split(" ", 1)[0] for line in written}
    if is_dc:
        emit_dataclass_annotations(own_annotations, ctx, field_lines, cls=cls, info=info)
    else:
        members = set(getattr(cls, "__members__", {})) if is_enum(cls) else set()  # already written as NAME = value
        fields_keep_defaults = is_protocol(cls) or transformed(cls, info, ctx)
        for attr_name, ann in own_annotations.items():
            if attr_name in skip or attr_name in members or (
                is_private_name(attr_name) and hidden_member(attr_name, ctx)
            ):
                continue
            text = declared_type(member_text(MemberKind.ATTRIBUTE, cls, written_annotation(info, attr_name), ann, ctx), ctx)
            if disables_hash(attr_name, text, "None" if vars(cls).get(attr_name, 0) is None else None):
                field_lines.append(disabled_hash_line(ctx))
                continue
            value = next((a.value_repr for a in info.attributes if a.name == attr_name), None) if info else None
            if (plain := unfinal(attr_name, text, info, ctx, cls=cls, value=vars(cls).get(attr_name, _NO_VALUE))):
                text = plain
            default = bare_final_default(text, value) or (" = ..." if value is not None and fields_keep_defaults else "")
            field_lines.append(f"    {attr_name}: {text}{default}")  # a protocol member with a value is implemented
    if is_attrs(cls):
        field_lines.extend(typed_attrs_fields(attrs_field_lines(cls, set(own_annotations) | skip, ctx, info=info), info, ctx))
    presets: dict[str, list[str]] = {}
    if not is_enum(cls):
        live = live_attribute_lines(cls, own_annotations, ctx, info, skip)
        field_lines.extend(class_vars(live, ctx) if is_dc or transformed(cls, info, ctx) else live)
        declared = declared_names(field_lines, info) | set(own_annotations)
        presets = preset_assignment_lines(info, declared, ctx)
        live_methods = {n for n, v in vars(cls).items() if type(v) is types.FunctionType}  # stubbed as methods
        field_lines.extend(source_attribute_lines(info, declared | set(presets) | live_methods, ctx))
        field_lines.extend(line for lines in presets.values() for line in lines)
        field_lines.extend(_inlined_fields(cls, declared_names(field_lines, info) | set(own_annotations) | skip, ctx))

    if include_docs:
        cls_doc_body = make_docstring_body(cls, "    ")
        if cls_doc_body != "...":
            lines.append(f"    {cls_doc_body}")

    fields = {line.strip().split(":", 1)[0] for line in field_lines if ":" in line and not line.strip().startswith("@")}
    skip = skip | set(presets)  # written from source, overloads included; the runtime sees the bound target
    method_stubs = _method_stubs(cls, info, is_dc, ctx, skip | {n for n in fields if n in own_annotations or _is_property(cls, n)})
    if info is not None and not is_enum(cls):
        extra_fields, extra_methods = _declared_only(cls, info, fields | skip | set(own_annotations), ctx)
        field_lines.extend(extra_fields)
        method_stubs.extend(extra_methods)
    field_lines = with_type_ignores(field_lines, info)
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
    writes them; a bare annotation there wins over the value the run time binds (``else: filter = _Shortcut()``)."""
    runtime = set(vars(cls)) - _built_descriptors(cls, info, ctx)
    names = {a.name for a in info.attributes if (a.name not in runtime or a.declares_only) and a.name not in taken}
    declared = dataclasses.replace(info, attributes=[a for a in info.attributes if a.name in names])
    fields = ast_attribute_lines(declared, ctx, "    ") if names else []
    methods: list[str] = []
    seen: set[str] = set()
    for nested in info.classes:  # ``class Inner:`` under TYPE_CHECKING in the class body
        if nested.name in runtime or nested.name in taken or nested.hint_ignore or hidden(nested.name, ctx.config):
            continue
        methods.append(emit_class_from_ast(nested, ctx, indent="    "))
    for m in info.methods:
        if m.name in runtime or m.name in taken or m.name in seen or hidden_member(m.name, ctx):
            continue
        group = [v for v in info.methods if v.name == m.name and v.is_overload] or [m]
        seen.add(m.name)
        methods.append("\n".join(line for variant in group for line in emit_method_from_ast(variant, ctx)))
    return fields, methods


def _built_descriptors(cls: type, info: ClassInfo, ctx: StubContext) -> set[str]:
    """Decorated methods an in-place build turned into descriptors (Cython's getset for ``@property``); written from source."""
    if not ctx.from_build:
        return set()
    return {m.name for m in info.methods if m.decorators and not callable(cls.__dict__.get(m.name))}


def _is_property(cls: type, name: str) -> bool:
    """True when *name* on *cls* is a property-like descriptor (stubbed by its field line instead)."""
    raw = cls.__dict__.get(name)
    kind = type(raw)
    return issubclass(kind, property) or (raw is not None and not callable(raw) and hasattr(kind, "__get__"))


def _has_doc(cls: type) -> bool:
    doc = getattr(cls, "__doc__", None)
    return bool(doc and doc.strip())


