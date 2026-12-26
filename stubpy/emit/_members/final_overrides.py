"""
``Final`` class attributes that an override makes invalid: overridden in a subclass, or overriding a writable base.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from stubpy.analysis.harvest import infer_type_from_literal
from stubpy.analysis.harvest.models import ClassInfo, VariableInfo
from stubpy.config.options import OverriddenFinal
from stubpy.resolve import get_own_annotations
from stubpy.resolve.static import ClassRef, SourceIndex, SourceModule, static_mro
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

from .._source.static import resolver_of
from ..annotations.source import declared_type, signature_text
from ..typetext import Binder, MemberKind, bind_written_name

_FINALS = ("Final", "typing.Final", "typing_extensions.Final")
_SCALARS = (bool, int, float, complex, str, bytes)
NO_VALUE = object()


def final_type(annotation: str) -> str | None:
    """The type a ``Final`` annotation declares: ``""`` for a bare ``Final``, ``None`` for any other annotation.

    Examples
    --------
    >>> final_type("Final"), final_type("Final[int]"), final_type("int")
    ('', 'int', None)
    """
    text = annotation.strip()
    if text in _FINALS:
        return ""
    head, bracket, rest = text.partition("[")
    return rest[:-1].strip() if bracket and head in _FINALS and rest.endswith("]") else None


def unfinal(name: str, annotation: str, info: ClassInfo | None, ctx: StubContext, *, cls: type | None = None,
            value: Any = NO_VALUE) -> str | None:
    """The plain annotation for ``Final`` class attribute *name* when an override makes the ``Final`` invalid,
    else ``None``.

    The ``Final`` is dropped (with a warning) when *name* overrides an attribute of a base (an in-package one,
    or in an import run an annotated one of any base), or when a class of the package overrides it or
    inherits it beside another class that binds it. The type is ``Final[T]``'s ``T``, else the annotation a
    class of the same module gives *name*, else the widened type of the value (``str``,
    ``tuple[str, ...]``) or ``Incomplete``, as a ``ClassVar`` when another class declares one.
    ``overridden_final = "keep"`` keeps every ``Final``.

    Parameters
    ----------
    name : str
        The attribute name.
    annotation : str
        Its stub annotation.
    info : ClassInfo or None
        The harvested class body.
    ctx : StubContext
        The current run context.
    cls : type, optional
        The live class, in an import run.
    value : object, optional
        The live value of the attribute.

    Returns
    -------
    str or None
        The annotation to write, or ``None`` to keep *annotation*.
    """
    declared = final_type(annotation)
    if declared is None or info is None or ctx.config.overridden_final is OverriddenFinal.KEEP:
        return None
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return None
    ref = ClassRef(module, info)
    reason, related = _overridden(ref, name, index, cls)
    if reason is None:
        return None
    here = [raw for raw, same, _ in related if raw and same and final_type(raw) is None]
    if not declared and here:
        text = declared_type(signature_text(MemberKind.ATTRIBUTE, here[0], ctx.module_namespace or None, ctx), ctx)
    else:
        text = declared or _value_type(name, info, value) or next(
            (t for _, _, other in related if other is not None and (t := _value_type(name, other, NO_VALUE))), "")
        if not text:
            Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
            text = "Incomplete"
        if any(raw.partition("[")[0].rpartition(".")[2] == "ClassVar" for raw, _, _ in related):
            text = f"{bind_written_name('ClassVar', ctx)}[{text}]"
    ctx.diagnostics.warning(Stage.EMIT, f"{ref.key}.{name}",
                            f"Final dropped; {reason} (set overridden_final = \"keep\" to keep it)")
    return text


def _overridden(ref: ClassRef, name: str, index: SourceIndex,
                cls: type | None) -> tuple[str | None, list[tuple[str, bool, ClassInfo | None]]]:
    """Why the ``Final`` of *name* goes (``None`` when it stays), and the annotations other classes give *name*,
    each with whether its class is in *ref*'s module, and its harvested body.

    The other classes are the bases that bind *name* and, for each subclass, the classes of its MRO that do.
    """
    resolver = resolver_of(index).names
    related: dict[str, tuple[str, bool, ClassInfo | None]] = {}
    reason = None
    for klass in static_mro(resolver, ref)[1:]:
        if isinstance(klass, ClassRef) and (attr := _bound(klass.info, name)) is not None:
            related.setdefault(klass.key, (attr.annotation_str or "", klass.module is ref.module, klass.info))
            reason = reason or f"overrides {klass.key}.{name}"
    if cls is not None:
        package = ref.module.name.partition(".")[0]
        for base in cls.__mro__[1:-1]:
            annotation = get_own_annotations(base).get(name)
            if annotation is None or base.__module__.partition(".")[0] == package:
                continue
            raw = annotation if isinstance(annotation, str) else repr(annotation).removeprefix("typing.")
            if "Final" not in raw:
                related.setdefault(f"{base.__module__}.{base.__qualname__}", (raw, False, None))
                reason = reason or f"overrides {base.__module__}.{base.__qualname__}.{name}"
    overriders: list[str] = []
    beside: list[str] = []
    for key, mro in _descendants(index, ref.module).get(ref.key, ()):
        others = [k for k in mro if k.key != ref.key and _bound(k.info, name) is not None]
        if others:
            (overriders if others[0].key == key else beside).append(key)
        for k in others:
            related.setdefault(k.key, (_bound(k.info, name).annotation_str or "", k.module is ref.module, k.info))
    if reason is None and overriders:
        reason = f"overridden in {_listed(overriders)}"
    elif reason is None and beside:
        reason = f"another base of {_listed(beside)} binds it too"
    return reason, [v for k, v in related.items() if k != ref.key]


def _listed(keys: list[str]) -> str:
    return ", ".join(keys[:3]) + (", ..." if len(keys) > 3 else "")


def _bound(info: ClassInfo, name: str) -> VariableInfo | None:
    return next((a for a in info.attributes if a.name == name), None)


def _descendants(index: SourceIndex, module: SourceModule) -> dict[str, list[tuple[str, list[ClassRef]]]]:
    """Every top-level class of *module*'s package, with its in-package MRO, by the key of each in-package ancestor it has."""
    root = _package_root(module.path)
    cached = index.descendants.get(root)
    if cached is not None:
        return cached
    found: dict[str, list[tuple[str, list[ClassRef]]]] = {}
    index.descendants[root] = found
    files = sorted(root.rglob("*.py")) if root.is_dir() else [root]
    resolver = resolver_of(index).names
    for path in files:
        try:
            source = index.module_at(path)
        except Exception:
            continue
        if source is None:
            continue
        for info in source.symbols.classes:
            mro = [k for k in static_mro(resolver, ClassRef(source, info)) if isinstance(k, ClassRef)]
            for klass in mro[1:]:
                found.setdefault(klass.key, []).append((mro[0].key, mro))
    return found


def _package_root(path: Path) -> Path:
    """The folder of the top-level package holding *path*, or the file itself for a lone module."""
    path = Path(path).resolve()
    folder = None
    parent = path.parent
    while (parent / "__init__.py").is_file():
        folder, parent = parent, parent.parent
    return folder if folder is not None else path


def _value_type(name: str, info: ClassInfo, value: Any) -> str:
    """The widened type of the attribute's value: from the live value, else from its source literal."""
    if value is not NO_VALUE:
        return _runtime_type(value)
    known: dict[str, str] = {}
    for attr in info.attributes:
        try:
            node = ast.parse(attr.value_repr or "", mode="eval").body if attr.value_repr else None
        except SyntaxError:
            node = None
        text = _widened(attr.inferred_type_str or (_literal_type(node, known) if node is not None else None))
        if text:
            known[attr.name] = text
        if attr.name == name:
            return text or ""
    return ""


def _literal_type(node: ast.expr, known: dict[str, str]) -> str | None:
    """The type of a literal, with ``a + b`` of two tuples of one item type kept as ``tuple[T, ...]``."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _widened(_literal_type(node.left, known))
        if left and left.startswith("tuple[") and left == _widened(_literal_type(node.right, known)):
            return left
    return infer_type_from_literal(node, known)


def _widened(text: str | None) -> str:
    """``tuple[T, ..., T]`` as ``tuple[T, ...]``, so an override with other items still matches.

    Examples
    --------
    >>> _widened("tuple[str, str]"), _widened("tuple[int, str]"), _widened("str")
    ('tuple[str, ...]', 'tuple[int, str]', 'str')
    """
    if not text or not text.startswith("tuple[") or not text.endswith("]"):
        return text or ""
    items = {item.strip() for item in text[6:-1].split(",")}
    return f"tuple[{items.pop()}, ...]" if len(items) == 1 and "[" not in text[6:-1] and "..." not in items else text


def _runtime_type(value: Any) -> str:
    """``int``, ``tuple[str, ...]``, ``list[int]`` ... for a scalar or a container of one scalar type, else ``""``.

    Examples
    --------
    >>> _runtime_type("#text"), _runtime_type(("a", "b")), _runtime_type([1, "a"]), _runtime_type(object())
    ('str', 'tuple[str, ...]', 'list', '')
    """
    if type(value) in _SCALARS:
        return type(value).__name__
    if type(value) in (tuple, list, set, frozenset):
        kinds = {type(v) for v in value}
        item = next(iter(kinds)).__name__ if len(kinds) == 1 and next(iter(kinds)) in _SCALARS else ""
        if type(value) is tuple:
            return f"tuple[{item}, ...]" if item else "tuple"
        return f"{type(value).__name__}[{item}]" if item else type(value).__name__
    return ""
