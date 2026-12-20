"""
Type aliases defined in private modules, which a stub writes as their value instead of their name.
"""
from __future__ import annotations

import ast
import sys
import types
from contextvars import ContextVar
from typing import Any

from stubpy._names import is_private_module
from stubpy.analysis.origins import is_named_type, origin_of
from stubpy.state.context import StubContext

_MISSING = object()
_HOME: ContextVar[dict[str, Any] | None] = ContextVar("stubpy_alias_home", default=None)
_INLINING: ContextVar[frozenset[int]] = ContextVar("stubpy_alias_inlining", default=frozenset())
_FAILED: ContextVar[list[bool] | None] = ContextVar("stubpy_alias_failed", default=None)


class _Cycle(Exception):
    """An alias whose value names itself, or holds a forward reference that binds nowhere."""


def alias_home() -> dict[str, Any] | None:
    """The namespace of the private module whose alias value is being inlined, else ``None``.

    Forward references in that value name classes of that module, so they bind there.
    """
    return _HOME.get()


def inlining(obj: Any) -> bool:
    """True when *obj* is an alias whose value is being inlined (rendering it again would not end)."""
    return id(obj) in _INLINING.get()


def unresolved() -> None:
    """Note that a forward reference in the value being inlined binds nowhere: the alias is not inlined."""
    failed = _FAILED.get()
    if failed is not None:
        failed.append(True)


def _plain_alias(obj: Any) -> bool:
    """True for an alias value (``int | str``, ``list[int]``, ``Literal[...]``), not a ``NewType`` or ``type`` alias."""
    return is_named_type(obj) and not hasattr(obj, "__supertype__") and type(obj).__name__ != "TypeAliasType"


def _private_from(module_name: str, viewer: str) -> bool:
    """True when *module_name* has a private part outside the packages the stub of *viewer* sits in."""
    parts, inside = module_name.split("."), viewer.split(".")
    return any(is_private_module(part) and parts[:i + 1] != inside[:i + 1] for i, part in enumerate(parts))


def is_hidden_alias(module_name: str, name: str, viewer: str = "") -> bool:
    """True when *name* lives in a private module that does not list it in ``__all__`` (written as its value).

    A private package does not hide its names from a stub inside it (*viewer*, the module being stubbed):
    that stub imports them from its sibling.

    Examples
    --------
    >>> is_hidden_alias("pkg.kinds", "Public"), is_hidden_alias("pkg._w.kinds", "Chain")
    (False, True)
    >>> is_hidden_alias("pkg._w.kinds", "Chain", viewer="pkg._w.lut")
    False
    """
    if not _private_from(module_name, viewer):
        return False
    exported = getattr(sys.modules.get(module_name), "__all__", None)
    return not isinstance(exported, (list, tuple)) or name not in exported


def _private_value(node: ast.expr, namespace: dict[str, Any], ctx: StubContext) -> tuple[Any, str]:
    """Return the alias object *node* names and its module when that private module hides it, else ``_MISSING``.

    An alias of the module that wrote *node* is inlined only when that module is the home of a value
    being inlined; the module being stubbed keeps its own.
    """
    if isinstance(node, ast.Name):
        obj = namespace.get(node.id, _MISSING)
        here = namespace.get("__name__")
        origin = origin_of(here, node.id) if isinstance(here, str) else None
        if (obj is _MISSING or origin is None or origin[0] == ctx.module_name
                or (origin[0] == here and namespace is not _HOME.get()) or not is_hidden_alias(*origin, ctx.module_name)):
            return _MISSING, ""
        return (obj, origin[0]) if _plain_alias(obj) else (_MISSING, "")
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        module = namespace.get(node.value.id)
        if not isinstance(module, types.ModuleType) or not is_hidden_alias(module.__name__, node.attr, ctx.module_name):
            return _MISSING, ""
        obj = getattr(module, node.attr, _MISSING)
        return (obj, module.__name__) if obj is not _MISSING and _plain_alias(obj) else (_MISSING, "")
    return _MISSING, ""


def _value_text(obj: Any, module: str, ctx: StubContext) -> str:
    """Render alias *obj*'s value with *module* as its home, recording the imports it needs in *ctx*."""
    from ..typetext import MemberKind, MemberType, accept, render_type

    if inlining(obj):
        raise _Cycle
    home = getattr(sys.modules.get(module), "__dict__", None)
    home_token = _HOME.set(home if isinstance(home, dict) else None)
    seen_token = _INLINING.set(_INLINING.get() | {id(obj)})
    failed: list[bool] = []
    failed_token = _FAILED.set(failed)
    try:
        found = render_type(MemberType(MemberKind.ALIAS_VALUE, runtime=obj), ctx)
    finally:
        _HOME.reset(home_token)
        _INLINING.reset(seen_token)
        _FAILED.reset(failed_token)
    if failed:
        raise _Cycle
    return accept(found, ctx) or ""


class _Substitute(ast.NodeTransformer):
    """Replace the type variables of an alias value, by name, with the arguments it is given."""

    def __init__(self, args: dict[str, ast.expr]) -> None:
        self.args = args

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return self.args.get(node.id, node)


class _Inliner(ast.NodeTransformer):
    """Replace names of private aliases with their rendered values, noting whether any changed."""

    def __init__(self, namespace: dict[str, Any], ctx: StubContext) -> None:
        self.namespace, self.ctx, self.changed = namespace, ctx, False

    def _swap(self, node: ast.expr, args: list[ast.expr] | None = None) -> ast.expr:
        obj, module = _private_value(node, self.namespace, self.ctx)
        params = getattr(obj, "__parameters__", ()) if obj is not _MISSING else ()
        if args is not None and len(args) != len(params):
            return node
        text = _value_text(obj, module, self.ctx) if obj is not _MISSING else ""
        try:
            value = ast.parse(text, mode="eval").body if text else None
        except SyntaxError:
            value = None
        if value is None:
            return node
        if args is not None:
            value = _Substitute({getattr(p, "__name__", ""): a for p, a in zip(params, args, strict=True)}).visit(value)
        self.changed = True
        return value

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return self._swap(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        """A generic alias given arguments is inlined with them in place of its type variables."""
        node.slice = self.visit(node.slice)
        if isinstance(node.value, (ast.Name, ast.Attribute)):
            args = list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]
            swapped = self._swap(node.value, args)
            if swapped is not node.value:
                return swapped
            if _private_value(node.value, self.namespace, self.ctx)[0] is not _MISSING:
                return node
        node.value = self.visit(node.value)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        swapped = self._swap(node)
        return swapped if swapped is not node else self.generic_visit(node)


def inline_private_aliases(text: str, namespace: dict[str, Any], ctx: StubContext) -> str | None:
    """Return the annotation *text* with each alias from a private module replaced by its value.

    An alias counts as private when its defining module has a ``_``-prefixed part and does not
    list the alias in ``__all__``; users of the stub cannot import such a name.  Public aliases,
    ``NewType`` and ``type`` statements keep their names.  Each value is rendered with its own
    module as home, so its forward references bind there and its private aliases are inlined in turn.

    Parameters
    ----------
    text : str
        The annotation as written in the source.
    namespace : dict
        The globals of the module the annotation was written in.
    ctx : StubContext
        The current run context; the value is rendered with its settings.

    Returns
    -------
    str or None
        The rewritten annotation, *text* unchanged when it names no private alias, or ``None`` when
        an alias's value names that alias again.

    Examples
    --------
    >>> inline_private_aliases("int | None", {}, StubContext())
    'int | None'
    """
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return text
    inliner = _Inliner(namespace, ctx)
    try:
        tree = inliner.visit(tree)
    except _Cycle:
        return None
    return ast.unparse(tree) if inliner.changed else text
