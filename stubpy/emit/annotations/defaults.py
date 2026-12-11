"""
Rendering of default values: a valid literal, an in-scope name, or ``...``.
"""
from __future__ import annotations

import ast
import enum
import inspect
import math
import types
from typing import Any

from stubpy._constants import ENUM_BASE_NAMES
from stubpy._names import is_private_name
from stubpy.analysis.harvest.models import NonLiteralDefault
from stubpy.emit._constants import MAX_DEFAULT_CONTAINER_ITEMS, MAX_DEFAULT_INT_BITS, MAX_DEFAULT_LITERAL_LEN
from stubpy.state.context import StubContext

from ..typetext import Binder

ELLIPSIS = "..."

__all__ = [
    "ELLIPSIS", "NonLiteralDefault", "default_to_str", "literal_arg", "module_attribute_default", "name_in_scope",
    "render_default",
]


def _literal(value: Any, depth: int, limit: bool) -> str | None:
    """Return *value* as literal source text, or ``None`` when it is not a plain literal."""
    kind = type(value)
    if value is None or kind is bool:
        return repr(value)
    if kind is int:
        return repr(value) if value.bit_length() <= MAX_DEFAULT_INT_BITS else None
    if kind is float:
        return repr(value) if math.isfinite(value) else None
    if kind is complex:
        return repr(value) if math.isfinite(value.real) and math.isfinite(value.imag) else None
    if kind in (str, bytes):
        text = repr(value)
        return text if not limit or len(text) <= MAX_DEFAULT_LITERAL_LEN else None
    if depth >= 2 or kind not in (tuple, list, dict) or len(value) > MAX_DEFAULT_CONTAINER_ITEMS:
        return None
    if kind is dict:
        items = [(_literal(k, depth + 1, limit), _literal(v, depth + 1, limit)) for k, v in value.items()]
        if any(k is None or v is None for k, v in items):
            return None
        return "{" + ", ".join(f"{k}: {v}" for k, v in items) + "}"
    parts = [_literal(v, depth + 1, limit) for v in value]
    if any(p is None for p in parts):
        return None
    if kind is list:
        return "[" + ", ".join(parts) + "]"  # type: ignore[arg-type]
    return "(" + ", ".join(parts) + ("," if len(parts) == 1 else "") + ")"  # type: ignore[arg-type]


def builtin_type_name(obj: Any, ctx: StubContext | None) -> str | None:
    """Return the stub name of a type defined in C: its builtin name, or ``types.X`` (importing :mod:`types`)."""
    binder = Binder(ctx)
    return binder.record(binder.bind_builtin(obj))


def name_in_scope(obj: Any, ctx: StubContext | None) -> str | None:
    """Return the stub expression naming class *obj*, registering its import, or ``None``.

    Builtins and classes of the current module need no import; otherwise the
    source's own import is reused, or an absolute import is added when the
    defining module is importable.
    """
    binder = Binder(ctx)
    return binder.record(binder.bind_object(obj))


def _enum_member(value: enum.Enum, ctx: StubContext | None) -> str | None:
    """Return ``Cls.MEMBER`` for an enum member reachable by name, else ``None`` (also for another module's private enum)."""
    name = value.name
    if type(value).__name__.startswith("_") and type(value).__module__ != getattr(ctx, "module_name", None):
        return None
    if not isinstance(name, str) or not name.isidentifier():
        return None
    try:
        if type(value)[name] is not value:
            return None
    except Exception:
        return None
    cls_text = name_in_scope(type(value), ctx)
    return f"{cls_text}.{name}" if cls_text else None


def _local_enum_names(ctx: StubContext | None) -> set[str]:
    """Return the names of enum classes defined in the module, from the symbol table."""
    table = getattr(ctx, "symbol_table", None) if ctx is not None else None
    if table is None:
        return set()
    names: set[str] = set()
    for cls_sym in table.classes():
        info = cls_sym.ast_info
        if info is not None and any(b.rpartition(".")[2] in ENUM_BASE_NAMES for b in info.bases):
            names.add(cls_sym.name)
    return names


def _local_member(owner: str, name: str, ctx: StubContext | None) -> bool:
    """True when ``owner.name`` is a member of a local enum, or an attribute of a local class typed as that class."""
    if owner in _local_enum_names(ctx):
        return True
    table = getattr(ctx, "symbol_table", None) if ctx is not None else None
    sym = table.get_class(owner) if table is not None else None
    info = sym.ast_info if sym is not None else None
    own_type = {owner, f"ClassVar[{owner}]"}
    return info is not None and any(a.name == name and a.annotation_str in own_type for a in info.attributes)


def _source_default(text: str, ctx: StubContext | None) -> str | None:
    """Keep an AST-only default that names something in scope: ``LocalEnum.MEMBER`` or an imported name.

    Imported names (``os.sep``, ``Mode.FAST`` after ``from m import Mode``)
    get their import recorded in *ctx*; private names (``np._NoValue``) and
    anything else give ``None``.
    """
    try:
        node = ast.parse(text, mode="eval").body
    except SyntaxError:
        return None
    root = node
    parts: list[str] = []
    while isinstance(root, ast.Attribute):
        parts.append(root.attr)
        root = root.value
    if isinstance(root, ast.Name):
        parts.append(root.id)
    if any(is_private_name(part) for part in parts):
        return None
    if not isinstance(root, ast.Name) or (root is node and ctx is None):
        return None
    if root is not node and isinstance(node.value, ast.Name) and _local_member(root.id, node.attr, ctx):
        return text
    stmt = (ctx.import_map.get(root.id) or ctx.extra_imports.get(root.id) or next(
        (v for k, v in ctx.extra_imports.items() if k.split(".")[0] == root.id and v.startswith("import ")), None,
    )) if ctx is not None else None
    if stmt is None or stmt.endswith("*"):
        return None
    Binder(ctx).record_import(root.id, stmt)  # type: ignore[union-attr]
    return text


def render_default(value: Any, ctx: StubContext | None = None) -> str:
    """Render a default value as stub text that always parses.

    Plain literals (``None``, bools, ints, finite floats, strings, bytes and
    small containers of these) are written as literals; enum members as
    ``Cls.MEMBER`` and classes by name when they are in scope (adding the
    import to *ctx*); everything else, including sentinels, ``inf``/``nan``
    and huge ints, as ``...``.

    Parameters
    ----------
    value : Any
        The default value.
    ctx : StubContext, optional
        Run context used to check names are in scope and to record imports.

    Returns
    -------
    str
        Source text for the default.

    Examples
    --------
    >>> render_default("it's")
    '"it\\'s"'
    >>> render_default(float("inf"))
    '...'
    >>> render_default(object())
    '...'
    """
    if isinstance(value, NonLiteralDefault):
        return _source_default(repr(value), ctx) or ELLIPSIS
    if isinstance(value, enum.Enum):
        return _enum_member(value, ctx) or ELLIPSIS
    if isinstance(value, type):
        return name_in_scope(value, ctx) or ELLIPSIS
    return _literal(value, 0, limit=True) or ELLIPSIS


def literal_arg(value: Any, ctx: StubContext | None = None) -> str | None:
    """Render one ``Literal[...]`` argument without length limits; ``None`` when impossible."""
    if isinstance(value, enum.Enum):
        return _enum_member(value, ctx)
    return _literal(value, 0, limit=False)


def default_to_str(default: Any, ctx: StubContext | None = None) -> str:
    """Render a parameter default as stub text; ``""`` for ``inspect.Parameter.empty``.

    Examples
    --------
    >>> default_to_str("black")
    "'black'"
    >>> default_to_str(None)
    'None'
    """
    if default is inspect.Parameter.empty:
        return ""
    return render_default(default, ctx)


def module_attribute_default(text: str | None, namespace: Any, ctx: StubContext) -> str | None:
    """Return a source default such as ``os.sep`` when it reads an attribute of an imported module, else ``None``.

    The evaluated value can depend on the platform (``os.sep``) or hide the
    name (``math.pi``); the source text keeps it.  The module is imported in
    the stub as the source imports it.
    """
    if not text or not isinstance(namespace, dict):
        return None
    try:
        node = ast.parse(text, mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Attribute):
        return None
    root = node
    while isinstance(root, ast.Attribute):
        root = root.value
    if not isinstance(root, ast.Name):
        return None
    module = namespace.get(root.id)
    if not isinstance(module, types.ModuleType) or module.__name__ != root.id:
        return None
    if ctx.module_namespace.get(root.id, module) is not module:
        return None
    Binder(ctx).record_import(root.id, f"import {root.id}", overwrite=False)
    return text
