"""
Source annotations that keep type-alias names, with the imports the receiving stub needs.
"""
from __future__ import annotations

import ast
import builtins
import inspect
import sys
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
    evaluated,
    harvested_source,
    nested_bare,
    nested_qualified,
    reachable_chains,
    render_type,
    respelled,
    staged,
    written_in,
)
from .private_aliases import inline_private_aliases, is_hidden_alias
from .registry import annotation_to_str


def raw_text(owner: Any, key: str) -> str | None:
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


def _written_by_stub(found: Binding, obj: Any, ctx: StubContext) -> bool:
    """False for a bare name only the module's run time binds: one the stub neither writes nor star-imports
    (set through ``globals()``, or a variable the stub leaves out), or one that is not a type (a module object)."""
    if found.statement is not None or "." in found.name or hasattr(builtins, found.name):
        return True
    if isinstance(obj, types.ModuleType):
        return False
    from ..variables import omitted_variable

    table = ctx.symbol_table
    defined = table.get(found.name, hidden=True) if table is not None else None
    return (table is None or (defined is not None and not omitted_variable(defined, ctx)) or found.name in ctx.import_map
            or found.name in TYPING_CANDIDATES or any(s.endswith("*") for s in ctx.import_map.values()))


def _bind_unevaluated(name: str, owner_ns: dict[str, Any], ctx: StubContext) -> Binding | None:
    """Bind *name*, which the module that wrote it does not bind at run time (a ``TYPE_CHECKING`` import)."""
    binder = Binder(ctx)
    found = binder.bind(name, MISSING, owner_ns)
    if found is None:
        module = owner_ns.get("__name__")
        there = ctx.source_module if owner_ns is ctx.module_namespace else harvested_source(
            sys.modules.get(module) if isinstance(module, str) else None, ctx)
        found = binder.bind(name, origin=there) if there is not None else None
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
    return aliased_text(raw_text(owner, key), namespace, ctx)


def aliased_text(text: str | None, namespace: dict[str, Any], ctx: StubContext) -> str | None:
    """Return the annotation *text*, written in *namespace*, when it names an alias that the stub can bind."""
    if not text:
        return None
    member = MemberType(MemberKind.ATTRIBUTE, source=SourceText(text, namespace))
    return accept(render_type(member, ctx, order=("source",), alias_only=True), ctx)


def aliased_type_text(text: str | None, namespace: dict[str, Any], ctx: StubContext, *,
                      require_alias: bool = True) -> TypeText | None:
    """:func:`aliased_text` as a :class:`TypeText`: *ctx* is left untouched.

    Without *require_alias*, any text whose names all bind is kept. :func:`~stubpy.emit.typetext.render_type`
    applies ``union_style`` before (so that the names it writes are bound too) and after.
    """
    if not text:
        return None
    with staged(ctx) as stage:
        text = inline_private_aliases(text, namespace, ctx)
        if text is None:
            return None
        try:
            tree = ast.parse(text, mode="eval").body
        except SyntaxError:
            return None
        roots = _roots(tree)
        if not roots:
            return None
        objects = {name: _lookup(name, namespace) for name, _ in roots}
        if require_alias and any(obj is MISSING for obj in objects.values()):
            return None
        candidates = list(objects.items()) + _chain_objects(tree, namespace)
        if require_alias and not any((is_named_type(obj) and not _is_typing_form(name, obj)) or aliases_typing_form(name, obj)
                   or _renamed_typevar(name, obj) or _declared_alias(name, ctx) or _parameterized(name, obj, namespace, ctx)
                   for name, obj in candidates):
            return None
        bindings: dict[str, Binding] = {}
        for name, obj in objects.items():
            if obj is MISSING and name in ctx.bindings:  # written by an inlined private alias, bound in its home
                bindings[name] = Binding(name, ctx.bindings[name].statement)  # keyed by root: ``types`` of ``types.X``
                continue
            found = _bind(name, obj, namespace, ctx) if obj is not MISSING else _bind_unevaluated(name, namespace, ctx)
            if found is None or (not require_alias and not _written_by_stub(found, obj, ctx)):
                return None
            bindings[name] = found
        text = reachable_chains(respelled(text, bindings), namespace, ctx)
        if text is None:
            return None
    return TypeText(text, stage.imports)


def _parameterized(name: str, obj: Any, namespace: dict[str, Any], ctx: StubContext) -> bool:
    """True for a plain name bound to a parameterized type (``CurveDescriptor = tuple[str, list[float]]``,
    ``Number = int | float``): an implicit alias, unless it comes from a private module that hides it (those
    are written as their value, see :func:`inline_private_aliases`)."""
    if "." in name:
        return False
    here = namespace.get("__name__")
    origin = origin_of(here, name) if isinstance(here, str) else None
    if origin is not None and origin[0] != here and is_hidden_alias(*origin, ctx.module_name):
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
    """Render *fn*'s annotation for *key* (``"return"`` or a parameter name): see :func:`signature_text`."""
    hints = get_hints_for_method(fn)
    owner = getattr(hints, "owner", None)
    kind = MemberKind.RETURN if key == "return" else MemberKind.PARAM
    source = raw_text(owner, key) if owner is not None else None
    return signature_text(kind, source, getattr(owner, "__globals__", None), ctx,
                          runtime=hints.get(key.lstrip("*"), MISSING), owner=owner)


def return_text(text: str | None, ctx: StubContext) -> str:
    """Render a return annotation written in the module being stubbed: see :func:`signature_text`."""
    return signature_text(MemberKind.RETURN, text, ctx.module_namespace, ctx)


def signature_text(kind: MemberKind, text: str | None, home: Any, ctx: StubContext, *, runtime: Any = MISSING,
                   fallback: str | None = None, owner: Any = None) -> str:
    """Render one parameter or return type, recording its imports in *ctx*.

    The source *text* is kept when every name in it binds where it was written, else the *runtime* annotation
    (by default, *text* evaluated in *home*) is rendered, else *fallback*; ``Incomplete`` when an annotation was
    written but none applies, else ``""``.

    Parameters
    ----------
    kind : MemberKind
        ``PARAM`` or ``RETURN``.
    text : str or None
        The annotation as written.
    home : dict or None
        The namespace of the module *text* was written in; ``None`` when unknown (the runtime annotation then
        comes first, and the text is kept unchecked).
    ctx : StubContext
        The stub being written.
    runtime : object, optional
        The evaluated annotation; a string (one left unevaluated) is treated as written text.
    fallback : str, optional
        An inferred or documented type; when nothing evaluates *text* (and it was written in the module being
        stubbed), *text* itself is the fallback.
    owner : object, optional
        The function the annotation belongs to: a runtime annotation imports names as its module does.

    Returns
    -------
    str
        The type text.
    """
    if runtime is inspect.Parameter.empty or runtime is inspect.Signature.empty:
        runtime = MISSING
    if isinstance(runtime, str):
        text, runtime = text or runtime, MISSING
    text = nested_qualified(text, ctx)
    if not isinstance(home, dict) or (not home and not ctx.module_namespace):
        home = None
    if runtime is MISSING:
        runtime = evaluated(text, home)
        if isinstance(runtime, str) and text.lstrip()[:1] in ("'", '"'):  # quoted: checked like written text
            text, runtime = runtime, evaluated(runtime, home)
    if runtime is MISSING and text and (owner is None or written_in(owner, ctx) is None):
        fallback = text  # nothing evaluates it: kept as written when its names bind
    member = MemberType(kind, source=SourceText(text, home) if text else None, runtime=runtime,
                        fallback=SourceText(fallback) if fallback else None)
    order = ("runtime", "source", "fallback") if home is None else ("source", "runtime", "fallback")
    written = accept(render_type(member, ctx, order=order, incomplete=True), ctx) or ""
    if written and owner is not None and runtime is not MISSING:
        bind_written_in(written, owner, ctx)
    return nested_bare(written, ctx) if kind in (MemberKind.ATTRIBUTE, MemberKind.FIELD) else written


def written_annotation(info: Any, name: str) -> str | None:
    """Return the annotation text the class body in *info* (a ``ClassInfo`` or ``None``) writes for *name*."""
    return next((a.annotation_str for a in info.attributes if a.name == name), None) if info is not None else None


def member_text(kind: MemberKind, cls: type, raw: str | None, runtime: Any, ctx: StubContext, *,
                owner: Any = None) -> str:
    """Render one type of a member of *cls* by :func:`signature_text`, its source text *raw* read in *cls*'s module.

    Parameters
    ----------
    kind : MemberKind
        ``ATTRIBUTE`` or ``FIELD``.
    cls : type
        The class that declares the member.
    raw : str or None
        The annotation as written (see :func:`written_annotation`).
    runtime : object
        Its evaluated annotation; ``MISSING`` when there is none.
    ctx : StubContext
        The stub being written.
    owner : object, optional
        Passed to :func:`signature_text`.

    Returns
    -------
    str
        The type text; ``""`` when there is none.
    """
    if cls.__module__ == ctx.module_name:
        namespace = ctx.module_namespace
    else:
        namespace = getattr(sys.modules.get(cls.__module__), "__dict__", None)
    home = namespace if isinstance(namespace, dict) and ctx.module_namespace else None
    written = signature_text(kind, raw, home, ctx, runtime=runtime, owner=owner)
    return written or (annotation_to_str(runtime, ctx) if runtime is not MISSING else "")


def declared_type(text: str, ctx: StubContext) -> str:
    """*text*, or ``Incomplete`` (imported) for a declaration whose type names nothing the stub can bind."""
    if text:
        return text
    Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
    return "Incomplete"
