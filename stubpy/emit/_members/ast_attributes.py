"""
AST-only class-body attribute lines: enum members, annotated fields and typed literals.
"""
from __future__ import annotations

import ast

from stubpy._constants import ENUM_BASE_NAMES
from stubpy._names import declared_dunder, is_dunder
from stubpy.analysis.harvest.models import ClassInfo, VariableInfo
from stubpy.resolve.static import (
    ClassRef,
    FuncRef,
    Opaque,
    enum_by_source,
    external_members,
    literal_default,
    static_mro,
)
from stubpy.state.context import StubContext

from .._source.static import bound_text, resolver_of
from ..annotations.defaults import ELLIPSIS, render_default
from ..annotations.source import declared_type, return_text, signature_text
from ..decorators import decorator_base_name
from ..special.dataclass import class_wide_kw_only
from ..typetext import Binder, MemberKind, bind_written_name, hidden_member, written_decorator
from .declarable_names import bare_final_default
from .final_overrides import unfinal
from .transforms import transformed

#: Bases whose annotated class attributes keep ``= ...``: a NamedTuple field default, a Protocol member a class
#: need not implement
_FIELD_DEFAULT_BASES: frozenset[str] = frozenset({"NamedTuple", "Protocol"})


_NONE_HASH_TYPES: frozenset[str] = frozenset({"None", "ClassVar[None]", "typing.ClassVar[None]"})


def disables_hash(name: str, annotation: str | None, value: str | None = None) -> bool:
    """True for a ``__hash__`` set or declared ``None``, which :func:`disabled_hash_line` writes."""
    return name == "__hash__" and (value == "None" or annotation in _NONE_HASH_TYPES)


def disabled_hash_line(ctx: StubContext, indent: str = "    ") -> str:
    """``__hash__: ClassVar[None]`` for a class that disables hashing, with the ignore every checker needs.

    ``object.__hash__`` is a method, so mypy reports the ``None`` override as an incompatible assignment.
    """
    return f"{indent}__hash__: {bind_written_name('ClassVar', ctx)}[None]  # type: ignore[assignment]"


def _base_names(ci: ClassInfo) -> set[str]:
    return {b.split("[")[0].rpartition(".")[2] for b in ci.bases}


def nested_alias_lines(ci: ClassInfo, ctx: StubContext, indent: str) -> list[str]:
    """``Alias: TypeAlias = Inner`` for each name *ci*'s body binds to one of its nested classes (``BMP = Plane``)."""
    nested = {c.name for c in ci.classes}
    return [f"{indent}{a.name}: {bind_written_name('TypeAlias', ctx)} = {a.value_repr}" for a in ci.attributes
            if a.annotation_str is None and a.value_repr in nested and a.value_repr != a.name
            and not hidden_member(a.name, ctx)]


def with_type_ignores(lines: list[str], ci: ClassInfo | None) -> list[str]:
    """*lines* with the source's ``# type: ignore[...]`` kept on each annotated attribute's line."""
    ignores = {a.name: a.type_ignore for a in ci.attributes if a.type_ignore} if ci is not None else {}
    if not ignores:
        return lines
    out = []
    for line in lines:
        name = line.strip().partition(":")[0]
        if name in ignores and "# type:" not in line and line.strip().startswith(f"{name}:"):
            line = f"{line}  {ignores.pop(name)}"
        out.append(line)
    return out


def source_enum(ci: ClassInfo | None, ctx: StubContext) -> bool:
    """True when the source makes *ci* an enum for type checkers, whatever the runtime class is."""
    if ci is None:
        return False
    if _base_names(ci) & ENUM_BASE_NAMES:
        return True
    return ctx.source_index is not None and ctx.source_module is not None and enum_by_source(
        ctx.source_index, ctx.source_module, ci)


def enum_member_source_lines(ci: ClassInfo, indent: str) -> list[str]:
    """``NAME = value`` for each member the source assigns in the body of the enum *ci*."""
    members: dict[str, str] = {}
    return [_enum_member_line(a, members, indent) for a in ci.attributes
            if a.annotation_str is None and a.value_repr is not None and not (a.name.startswith("_") and a.name.endswith("_"))
            and not is_dunder(a.name)]


def _enum_member_line(attr: VariableInfo, members: dict[str, str], indent: str) -> str:
    """Return ``NAME = literal``, ``ALIAS = NAME`` or ``NAME = ...``; *members* maps rendered values to first names.

    A member repeating an earlier literal value is an alias, as at runtime.
    """
    value = attr.value_repr or ""
    if value in members.values():
        return f"{indent}{attr.name} = {value}"
    rendered = render_default(literal_default(value)) if value else ELLIPSIS
    if rendered != ELLIPSIS and rendered in members:
        return f"{indent}{attr.name} = {members[rendered]}"
    members.setdefault(rendered if rendered != ELLIPSIS else f"<{attr.name}>", attr.name)
    return f"{indent}{attr.name} = {rendered}"


def attribute_lines(ci: ClassInfo, ctx: StubContext, indent: str) -> list[str]:
    """Return the class-body attribute lines: enum members, annotated fields, typed literals."""
    bases = _base_names(ci)
    is_enum = source_enum(ci, ctx)
    is_dataclass = any(decorator_base_name(d) == "dataclass" for d in ci.decorators)
    every_keyword = is_dataclass and class_wide_kw_only(ci.decorators)
    keeps_defaults = bool(bases & _FIELD_DEFAULT_BASES) or is_dataclass or transformed(None, ci, ctx)
    lines: list[str] = []
    keyword_fields: list[str] = []
    sentinel = False
    members: dict[str, str] = {}
    nested = {c.name for c in ci.classes}
    annotated_above = _ancestor_annotations(ci, ctx)
    for attr in ci.attributes:
        name = attr.name
        if is_dataclass and attr.annotation_str is not None:
            if _is_kw_only_sentinel(attr.annotation_str):
                lines.append(f"{indent}{name}: {bind_written_name(attr.annotation_str, ctx)}")
                sentinel = True
                continue
            if (field := _field_keywords(attr.value_repr)) is not None and not hidden_member(name, ctx):
                text = declared_type(signature_text(MemberKind.ATTRIBUTE, attr.annotation_str,
                                                    ctx.module_namespace or None, ctx), ctx)
                if _is_constant(field.get("init"), False):
                    Binder(ctx).record_import("field", "from dataclasses import field", overwrite=False)
                    lines.append(f"{indent}{name}: {text} = field(init=False)")
                    continue
                if _is_constant(field.get("kw_only"), True) and not sentinel and not every_keyword:
                    default = " = ..." if {"default", "default_factory"} & field.keys() else ""
                    keyword_fields.append(f"{indent}{name}: {text}{default}")
                    continue
        if disables_hash(name, attr.annotation_str, attr.value_repr):
            lines.append(disabled_hash_line(ctx, indent))
            continue
        if (is_dunder(name) and not declared_dunder(name) and attr.annotation_str is None) or (
                is_enum and name.startswith("_") and name.endswith("_")):
            continue  # an annotated dunder (``__slots__: ClassVar[...]``) is a declaration: keep it
        if hidden_member(name, ctx) and not is_enum and not is_dunder(name):
            continue
        if is_enum and attr.annotation_str is None:
            lines.append(_enum_member_line(attr, members, indent))
        elif attr.annotation_str is not None:
            text = declared_type(signature_text(MemberKind.ATTRIBUTE, attr.annotation_str, ctx.module_namespace or None, ctx),
                            ctx)
            text = unfinal(name, text, ci, ctx) or text
            default = " = ..." if keeps_defaults and attr.value_repr is not None else bare_final_default(text, attr.value_repr)
            lines.append(f"{indent}{name}: {text}{default}")
        elif attr.annotation_str is None and attr.value_repr in nested and attr.value_repr != name:
            continue  # written after the nested classes by nested_alias_lines
        elif (prop := _property_lines(attr, ci, ctx, indent)) is not None:
            lines.extend(prop)
        elif attr.inferred_type_str and attr.inferred_type_str != "None" and name not in annotated_above:
            lines.append(f"{indent}{name}: {bind_written_name(attr.inferred_type_str, ctx)}")
    if keyword_fields:  # kw-only fields take no place in __init__'s positional order, so after KW_ONLY they mean the same
        if not sentinel:
            lines.append(f"{indent}_: {bind_written_name('KW_ONLY', ctx)}")
        lines.extend(keyword_fields)
    return lines


def _ancestor_annotations(ci: ClassInfo, ctx: StubContext) -> set[str]:
    """The class attributes an override inherits the type of: those in-package ancestors annotate, and any
    member an ancestor from outside the package binds (its stub may declare it ``ClassVar``)."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or not ci.bases or not any(
            a.annotation_str is None and a.inferred_type_str for a in ci.attributes):
        return set()
    found: set[str] = set()
    for klass in static_mro(resolver_of(index).names, ClassRef(module, ci))[1:]:
        if isinstance(klass, ClassRef):
            found.update(a.name for a in klass.info.attributes if a.annotation_str is not None)
        elif isinstance(klass, Opaque) and klass.origin is not None:
            found |= external_members(klass.origin)
    return found


def _is_kw_only_sentinel(annotation: str) -> bool:
    """True for ``_: KW_ONLY``: the fields after it are keyword-only."""
    return annotation.rpartition(".")[2] == "KW_ONLY"


def _field_keywords(value: str | None) -> dict[str, ast.expr] | None:
    """The keywords of a ``field(...)`` / ``dataclasses.field(...)`` value, else ``None``."""
    try:
        node = ast.parse(value or "", mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Call):
        return None
    head = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
    return {k.arg: k.value for k in node.keywords if k.arg} if head == "field" else None


def _is_constant(node: ast.expr | None, value: bool) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


_PROPERTY_CALLS = {"property": "property", "cached_property": "cached_property"}


def _property_lines(attr: VariableInfo, ci: ClassInfo, ctx: StubContext, indent: str) -> list[str] | None:
    """``center = property(fget, fset, doc=...)`` (lambdas or method names) as ``@property`` with a setter when one is
    given; the getter's type comes from the annotated method it is or calls. ``None`` for any other value."""
    try:
        node = ast.parse(attr.value_repr or "", mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Call):
        return None
    head = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
    decorator = _PROPERTY_CALLS.get(head)
    if decorator is None:
        return None
    keywords = {k.arg: k.value for k in node.keywords if k.arg}
    fget = node.args[0] if node.args else keywords.get("fget") or keywords.get("func")
    fset = node.args[1] if len(node.args) > 1 else keywords.get("fset")
    returns = getter_type(fget, ci, ctx)
    ret = f" -> {returns}" if returns else ""
    lines = [f"{indent}@{written_decorator(decorator, ctx)}", f"{indent}def {attr.name}(self){ret}: ..."]
    if fset is not None and decorator == "property":
        value = f"value: {returns}" if returns else "value"
        lines += [f"{indent}@{attr.name}.setter", f"{indent}def {attr.name}(self, {value}) -> None: ..."]
    return lines


def getter_type(fget: ast.expr | None, ci: ClassInfo, ctx: StubContext) -> str:
    """The return type of the method *fget* names (``getter`` or ``Cls.getter``), or that a lambda *fget* calls as
    ``self.method(...)``."""
    if isinstance(fget, ast.Lambda) and isinstance(fget.body, ast.Call) and isinstance(fget.body.func, ast.Attribute):
        target = fget.body.func.attr
    elif isinstance(fget, ast.Name):
        target = fget.id
    elif isinstance(fget, ast.Attribute) and ctx.source_module is not None and ctx.source_index is not None:
        ref = resolver_of(ctx.source_index).names.expression(ctx.source_module, ast.unparse(fget), None)
        if not isinstance(ref, FuncRef) or ref.owner is None or ref.info.raw_return_annotation is None:
            return ""
        ret: str | None = ref.info.raw_return_annotation
        if ref.module is not ctx.source_module:
            ret = bound_text(ref.info.raw_return_annotation, ref.module, ctx)
        return return_text(ret, ctx) if ret is not None else ""
    else:
        return ""
    method = next((m for m in ci.methods if m.name == target and not m.is_overload), None)
    return return_text(method.raw_return_annotation, ctx) if method is not None else ""
