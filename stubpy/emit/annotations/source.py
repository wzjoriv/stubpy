"""
Source annotations that keep type-alias names, with the imports the receiving stub needs.
"""
from __future__ import annotations

import ast
import builtins
import inspect
import sys
import types
import typing
from typing import Any

from stubpy._constants import TYPING_BACKPORTS, TYPING_CANDIDATES
from stubpy.analysis.origins import is_named_type, origin_of, relative_module
from stubpy.resolve import function_info_of, get_hints_for_method
from stubpy.state.context import StubContext

from ..typetext import TypeText, accept, bind_written_in, staged
from .defaults import name_in_scope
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
    return getattr(builtins, name, _MISSING)


_MISSING = object()
_TYPEVARS: tuple[type, ...] = tuple(t for t in (getattr(typing, n, None) for n in ("TypeVar", "ParamSpec", "TypeVarTuple"))
                                    if isinstance(t, type))


def _bind(name: str, obj: Any, owner_ns: dict[str, Any], ctx: StubContext) -> bool:
    """Make *name* (bound to *obj* where the annotation was written) available in the stub; ``False`` if impossible."""
    if getattr(builtins, name, _MISSING) is obj:
        return True
    if (name in TYPING_CANDIDATES or name in TYPING_BACKPORTS) and getattr(obj, "__module__", "") in (
        "typing", "typing_extensions", "collections.abc", "abc", "builtins",
    ):
        return True
    here = ctx.module_namespace.get(name, _MISSING)
    if here is not _MISSING and here is not obj:
        return False
    if owner_ns is ctx.module_namespace or here is obj:
        stmt = ctx.import_map.get(name)
        if stmt is not None and not stmt.endswith("*"):
            ctx.extra_imports[name] = stmt
        return stmt is not None or here is not _MISSING
    if isinstance(obj, type) and not _aliases_typing_form(name, obj):
        return name_in_scope(obj, ctx) == name
    module_name = owner_ns.get("__name__")
    origin = origin_of(module_name, name) if isinstance(module_name, str) else None
    if origin is None or not _exported(*origin):
        return False
    target, there = origin
    is_package = "__path__" in ctx.module_namespace
    source = relative_module(target, ctx.module_name, is_package)
    ctx.extra_imports[name] = f"from {source} import {there}" + (f" as {name}" if there != name else "")
    return True


def _exported(module_name: str, name: str) -> bool:
    """Return ``True`` when the stub of *module_name* will define *name*: public and in ``__all__`` if any."""
    if name.startswith("_"):
        return False
    module = sys.modules.get(module_name)
    names = getattr(module, "__all__", None) if module is not None else None
    return not isinstance(names, (list, tuple)) or name in names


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
                obj = getattr(obj, part, _MISSING)
            except Exception:
                obj = _MISSING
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
    return accept(aliased_type_text(text, namespace, ctx), ctx)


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
        if any(obj is _MISSING for obj in objects.values()):
            return None
        candidates = list(objects.items()) + _chain_objects(tree, namespace)
        if not any((is_named_type(obj) and not _is_typing_form(name, obj)) or _aliases_typing_form(name, obj)
                   or _renamed_typevar(name, obj) or _declared_alias(name, ctx) or _parameterized(name, obj, namespace)
                   for name, obj in candidates):
            return None
        if not all(_bind(name, obj, namespace, ctx) for name, obj in objects.items()):
            return None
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
    return isinstance(obj, _TYPEVARS) and "." not in name and getattr(obj, "__name__", name) != name


def _aliases_typing_form(name: str, obj: Any) -> bool:
    """Return ``True`` for a module name bound to a ``typing`` form under another name, such as ``Value = Any``."""
    return (getattr(obj, "__module__", "") in ("typing", "typing_extensions") and "." not in name
            and name not in TYPING_CANDIDATES and name not in TYPING_BACKPORTS and not isinstance(obj, _TYPEVARS))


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
