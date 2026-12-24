"""
Base-class lists of a live class: bases, metaclass and class keywords.
"""
from __future__ import annotations

import abc
import sys
import types
import typing
from typing import Any

from stubpy.analysis.harvest.models import ClassInfo
from stubpy.analysis.symbols.models import ClassSymbol
from stubpy.emit.typetext import MemberKind, bind_written_name, written_type
from stubpy.state.context import StubContext

from .._source.abstract import leaves_protocol_attributes
from ..annotations import annotation_to_str
from ..annotations.source import aliased_text
from ..special.detect import inline_namedtuple_base, is_enum, is_namedtuple, is_protocol, is_typeddict


def _metaclass_keyword(cls: type, ctx: StubContext, info: ClassInfo | None = None) -> list[str]:
    """Return ``["metaclass=M"]`` when *cls* declares a metaclass its bases do not already have, or leaves
    abstract members of its bases abstract."""
    meta = type(cls)
    if meta is type or (any(isinstance(b, meta) for b in cls.__bases__ if b is not object)
                        and not inherits_abstract(cls)):
        if info is not None and isinstance(cls, abc.ABCMeta) and not is_protocol(cls) and (
                leaves_protocol_attributes(info, ctx)):
            return [f"metaclass={annotation_to_str(abc.ABCMeta, ctx)}"]
        return []
    if is_enum(cls) or is_typeddict(cls) or is_namedtuple(cls) or not _reachable(meta):
        return []
    return [f"metaclass={annotation_to_str(meta, ctx)}"]


def inherits_abstract(cls: type) -> bool:
    """True when *cls* leaves abstract members of its bases abstract: in a stub it must then name its metaclass,
    or type checkers report it (a ``.pyi`` rule only; protocols are exempt).

    Examples
    --------
    >>> import abc
    >>> class Base(abc.ABC):
    ...     @abc.abstractmethod
    ...     def run(self): ...
    >>> class Pass(Base): ...
    >>> inherits_abstract(Pass), inherits_abstract(Base)
    (True, False)
    """
    abstract = getattr(cls, "__abstractmethods__", None)
    if not abstract or is_protocol(cls):
        return False
    try:
        return any(name not in vars(cls) for name in abstract)
    except TypeError:
        return False


def _reachable(cls: type) -> bool:
    """True when *cls* is found at ``module.qualname``; a class built inside a function (pandas' ``ABCBase``
    metaclass, made by ``type(...)`` in a factory) has no name a stub can use."""
    obj: object = sys.modules.get(cls.__module__)
    for part in cls.__qualname__.split("."):
        obj = getattr(obj, part, None)
    return obj is cls


def base_names(cls: type, ctx: StubContext, info: ClassInfo | None = None) -> list[str]:
    """Return the base-class strings, a metaclass keyword and the source's ``__init_subclass__`` keywords."""
    keywords = [b for b in info.bases if _is_class_keyword(b)] if info is not None else []
    for keyword in keywords:
        bind_written_name(keyword.partition("=")[2], ctx)
    spelled = _source_spellings(cls, info, ctx)
    plain = _plain_base_names(cls, ctx, spelled)
    return _with_source_subscripts(plain, info, ctx) + _metaclass_keyword(cls, ctx, info) + keywords


def _source_spellings(cls: type, info: ClassInfo | None, ctx: StubContext) -> dict[int, str]:
    """``{id(base): text}`` for each plain base the source names by a binding of its module that holds the runtime
    base, so ``class P(FastFlag)`` stays ``FastFlag`` when ``FastFlag = _FastFlag`` at run time (and ``IntFlag``
    for type checkers)."""
    found: dict[int, str] = {}
    for text in info.bases if info is not None and ctx.module_namespace else ():
        if "[" in text or _is_class_keyword(text):
            continue
        head, *rest = text.split(".")
        obj = ctx.module_namespace.get(head, _MISSING)
        for part in rest:
            obj = getattr(obj, part, _MISSING)
        if obj is not _MISSING and any(b is obj for b in cls.__bases__):
            found.setdefault(id(obj), text)
    return found


_MISSING = object()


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
        out.append(written_type(MemberKind.BASE, source, ctx) or base if source else base)
    heads = {b.partition("[")[0].rpartition(".")[2] for b in out}
    for head, text in written.items():
        if head in ("Generic", "Protocol") and head not in heads:
            out.append(written_type(MemberKind.BASE, text, ctx) or text)
    return out


def _is_class_keyword(base: str) -> bool:
    """Return ``True`` for a ``name=value`` class keyword other than ``metaclass``."""
    head = base.partition("=")[0]
    return head.isidentifier() and head != "metaclass" and "=" in base


def _stub_binding(base: type, ctx: StubContext) -> str | None:
    """The name of the class the stub defines for *base*, a module binding of it; ``None`` when there is none."""
    table = ctx.symbol_table
    if table is None:
        return None
    return next((k for k, v in list(ctx.module_namespace.items()) if v is base and isinstance(table.get(k), ClassSymbol)),
                None)


def _misplaced(base: type) -> bool:
    """True when the loaded module *base*'s ``__module__`` names holds nothing at its ``__qualname__`` (a namedtuple
    made in a compiled module claims ``_frozen_importlib``)."""
    module = sys.modules.get(getattr(base, "__module__", None) or "")
    qualname = getattr(base, "__qualname__", "")
    if module is None or not isinstance(qualname, str) or "<locals>" in qualname:
        return False
    found: Any = module
    for part in qualname.split("."):
        found = getattr(found, part, None)
    return found is None


def _unnameable_base(base: type, cls: type, ctx: StubContext) -> bool:
    """True when no stub can name *base*: built inside another function (tornado's ``abstract_base_test``), or
    built at run time under a name its module does not bind (Django's ``BaseManager.from_queryset``).

    A base built in the same function as *cls*, a builtin type :mod:`types` names (``type(importlib)`` is
    ``types.ModuleType``, whose qualname ``builtins`` lacks), or a class the stub defines under a module binding is
    nameable. Another binding names it only when its own ``__module__`` holds it there too.
    """
    qualname = getattr(base, "__qualname__", "")
    if not isinstance(qualname, str):
        return False
    if "<locals>" in qualname:
        return qualname.rpartition("<locals>")[0] != str(getattr(cls, "__qualname__", "")).rpartition("<locals>")[0]
    if not _misplaced(base):
        return False  # found at home, or bound to something else there (a decorator's replacement)
    if any(v is base for v in vars(types).values()):
        return False
    return _stub_binding(base, ctx) is None


def _plain_base_names(cls: type, ctx: StubContext, spelled: dict[int, str] | None = None) -> list[str]:
    """Return the base-class strings, preferring the class's own ``__orig_bases__`` to keep subscripts, and the
    source's spelling (*spelled*) of a base its runtime name would not reach."""
    orig_bases = cls.__dict__.get("__orig_bases__")
    bases: list[str] = []
    if orig_bases:
        typed_dict = getattr(typing, "TypedDict", None)
        for b in orig_bases:
            if b is object:
                continue
            if b is typed_dict:
                bases.append(bind_written_name("TypedDict", ctx))
                continue
            b_str = annotation_to_str(b, ctx)
            if b_str and b_str not in ("object", ""):
                bases.append(b_str)
        return bases
    for b in cls.__bases__:
        if b is object:
            continue
        if (b is tuple or inline_namedtuple_base(b)) and is_namedtuple(cls):
            bases.append(bind_written_name("NamedTuple", ctx))
            continue
        if spelled and id(b) in spelled and spelled[id(b)].rpartition(".")[2] != b.__name__ \
                and not _unnameable_base(b, cls, ctx):
            bases.append(written_type(MemberKind.BASE, spelled[id(b)], ctx) or spelled[id(b)])
            continue
        text = (_misplaced(b) and _stub_binding(b, ctx)) or annotation_to_str(b, ctx)
        if _unnameable_base(b, cls, ctx):
            bases.extend(n for n in _plain_base_names(b, ctx) if n not in bases)
        elif text == cls.__name__ and b is not cls:
            bases.extend(_plain_base_names(b, ctx))
        else:
            bases.append(text)
    return bases


def unnameable_ancestors(cls: type, ctx: StubContext) -> list[type]:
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
