"""
Source annotations that keep type-alias names, with the imports the receiving stub needs.
"""
from __future__ import annotations

import ast
import builtins
import inspect
import types
from typing import Any

from stubpy._constants import TYPING_BACKPORTS, TYPING_CANDIDATES
from stubpy.analysis.origins import is_named_type, origin_of
from stubpy.resolve import function_info_of, get_hints_for_method
from stubpy.state.context import StubContext

from ..typetext import (
    MISSING,
    TYPEVARS,
    Binder,
    Binding,
    MemberKind,
    MemberType,
    SourceText,
    TypeText,
    accept,
    aliases_typing_form,
    bind_written_in,
    render_type,
    respelled,
    staged,
)
from .private_aliases import inline_private_aliases, is_hidden_alias
from .registry import annotation_to_str
from .style import restyle


def _raw_text(owner: Any, key: str) -> str | None:
    """Return the source text of *owner*'s annotation for *key* (a param key or ``"return"``)."""
    name = key.lstrip("*")
    try:
        annotations = getattr(owner, "__annotations__", None)
    except Exception:
        annotations = None
    value = annotations.get(name) if isinstance(annotations, dict) else None
    if isinstance(value, str):
        return value
    info = function_info_of(owner)
    if info is None:
        return None
    return info.raw_return_annotation if key == "return" else info.raw_arg_annotations.get(key)


def _roots(tree: ast.expr) -> list[tuple[str, ast.expr]] | None:
    """Return ``(root_name, node)`` per name or dotted name; ``None`` when a string is not a ``Literal`` argument."""
    found: list[tuple[str, ast.expr]] = []
    literal_args: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and (
            (isinstance(node.value, ast.Name) and node.value.id == "Literal")
            or (isinstance(node.value, ast.Attribute) and node.value.attr == "Literal")
        ):
            literal_args.update(id(n) for n in ast.walk(node.slice))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in literal_args:
            return None
        if isinstance(node, ast.Name):
            found.append((node.id, node))
    return found


def _lookup(name: str, namespace: dict[str, Any]) -> Any:
    if name in namespace:
        return namespace[name]
    return getattr(builtins, name, MISSING)


def _bind(name: str, obj: Any, owner_ns: dict[str, Any], ctx: StubContext) -> Binding | None:
    """Make *name* (bound to *obj* where the annotation was written) available in the stub; ``None`` if impossible."""
    binder = Binder(ctx)
    found = binder.bind(name, obj, owner_ns)
    binder.record(found)
    return found


def _chain_objects(tree: ast.expr, namespace: dict[str, Any]) -> list[tuple[str, Any]]:
    """Return ``(dotted_name, object)`` for each attribute chain rooted at a name, such as ``types.Length``."""
    found: list[tuple[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        parts: list[str] = []
        cur: ast.expr = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if not isinstance(cur, ast.Name):
            continue
        obj = _lookup(cur.id, namespace)
        for part in reversed(parts):
            try:
                obj = getattr(obj, part, MISSING)
            except Exception:
                obj = MISSING
        found.append((".".join([cur.id, *reversed(parts)]), obj))
    return found


def source_annotation(owner: Any, key: str, ctx: StubContext) -> str | None:
    """Return *owner*'s annotation for *key* as written in its source, when that keeps a type-alias name.

    Runtime evaluation expands aliases (``LengthLike`` becomes
    ``Length | float | int | str``); the source text keeps them.  The text
    is used only when it names at least one alias or ``NewType`` and every
    name in it can be made available in the stub being written (imports are
    recorded in *ctx*); ``None`` otherwise, so the caller renders the
    evaluated annotation.  ``union_style`` is applied to the text.
    """
    namespace = getattr(owner, "__globals__", None)
    if not isinstance(namespace, dict) or not ctx.module_namespace:
        return None
    return aliased_text(_raw_text(owner, key), namespace, ctx)


def aliased_text(text: str | None, namespace: dict[str, Any], ctx: StubContext) -> str | None:
    """Return the annotation *text*, written in *namespace*, when it names an alias that the stub can bind."""
    if not text:
        return None
    member = MemberType(MemberKind.PARAM, source=SourceText(text, namespace))
    return accept(render_type(member, ctx, order=("source",)), ctx)


def aliased_type_text(text: str | None, namespace: dict[str, Any], ctx: StubContext) -> TypeText | None:
    """:func:`aliased_text` as a :class:`TypeText`: *ctx* is left untouched."""
    if not text:
        return None
    with staged(ctx) as stage:
        text = inline_private_aliases(text, namespace, ctx)
        try:
            tree = ast.parse(text, mode="eval").body
        except SyntaxError:
            return None
        roots = _roots(tree)
        if not roots:
            return None
        objects = {name: _lookup(name, namespace) for name, _ in roots}
        if any(obj is MISSING for obj in objects.values()):
            return None
        candidates = list(objects.items()) + _chain_objects(tree, namespace)
        if not any((is_named_type(obj) and not _is_typing_form(name, obj)) or aliases_typing_form(name, obj)
                   or _renamed_typevar(name, obj) or _declared_alias(name, ctx) or _parameterized(name, obj, namespace)
                   for name, obj in candidates):
            return None
        bindings: dict[str, Binding] = {}
        for name, obj in objects.items():
            found = _bind(name, obj, namespace, ctx)
            if found is None:
                return None
            bindings[name] = found
        text = respelled(text, bindings)
    return TypeText(restyle(text, getattr(ctx.config, "union_style", "modern") == "modern"), stage.imports)


def _parameterized(name: str, obj: Any, namespace: dict[str, Any]) -> bool:
    """True for a plain name bound to a parameterized type (``CurveDescriptor = tuple[str, list[float]]``,
    ``Number = int | float``): an implicit alias, unless it comes from a private module that hides it (those
    are written as their value, see :func:`inline_private_aliases`)."""
    if "." in name:
        return False
    here = namespace.get("__name__")
    origin = origin_of(here, name) if isinstance(here, str) else None
    if origin is not None and origin[0] != here and is_hidden_alias(*origin):
        return False
    if isinstance(obj, (types.GenericAlias, types.UnionType)):
        return True
    return type(obj).__module__ in ("typing", "typing_extensions") and all(
        inspect.getattr_static(obj, attr, None) is not None for attr in ("__origin__", "__args__"))


def _declared_alias(name: str, ctx: StubContext) -> bool:
    """True when the module declares *name* as a type alias, even one whose runtime value is only a string
    (pydantic-core's ``SerSchema: TypeAlias = '...'``)."""
    table = ctx.symbol_table
    return table is not None and type(table.get(name, hidden=True)).__name__ == "AliasSymbol"


def _is_typing_form(name: str, obj: Any) -> bool:
    """Return ``True`` for ``typing`` special forms such as ``Optional`` that only look like aliases."""
    return getattr(obj, "__module__", "") in ("typing", "typing_extensions") and (
        name in TYPING_CANDIDATES or name in TYPING_BACKPORTS
    )


def _renamed_typevar(name: str, obj: Any) -> bool:
    """Return ``True`` for a TypeVar bound under another name (pandas ``NDFrameT = T`` outside ``TYPE_CHECKING``)."""
    return isinstance(obj, TYPEVARS) and "." not in name and getattr(obj, "__name__", name) != name


def hint_text(fn: Any, key: str, ctx: StubContext) -> str:
    """Render *fn*'s annotation for *key* (``"return"`` or a parameter name), keeping alias names from the source."""
    hints = get_hints_for_method(fn)
    owner = getattr(hints, "owner", None)
    text = source_annotation(owner, key, ctx) if owner is not None else None
    if text is not None:
        return text
    text = annotation_to_str(hints.get(key.lstrip("*"), inspect.Parameter.empty), ctx)
    if text and owner is not None:
        bind_written_in(text, owner, ctx)
    return text
