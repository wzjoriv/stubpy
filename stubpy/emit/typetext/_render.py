"""
One member's type, from its source text, runtime value and fallback, rendered as a :class:`TypeText`.
"""
from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from stubpy.analysis.typeexpr import is_type_expression
from stubpy.state.context import StubContext

from ._binder import MISSING, Binder
from ._chains import reachable_chains
from ._cython import SUPPLIED, cython_aliases, cython_names, pure_cython_text
from ._modern import modern_type_text
from ._scope import qualify_shadowed
from ._source_names import bind_own_imports, binds_in_stub, root_names
from ._style import style_text
from ._text import TypeText, accept, staged

Step = Literal["source", "runtime", "fallback"]


class MemberKind(enum.Enum):
    """Where a type is written in the stub."""

    PARAM = "param"
    RETURN = "return"
    ATTRIBUTE = "attribute"
    FIELD = "field"
    VARIABLE = "variable"
    ALIAS_VALUE = "alias_value"
    BASE = "base"
    METACLASS = "metaclass"
    TYPEVAR_BOUND = "typevar_bound"


_BOUND_KINDS = frozenset({MemberKind.PARAM, MemberKind.RETURN, MemberKind.ATTRIBUTE, MemberKind.FIELD,
                          MemberKind.VARIABLE, MemberKind.ALIAS_VALUE, MemberKind.TYPEVAR_BOUND})


@dataclass(frozen=True)
class SourceText:
    """Annotation text as written, and the namespace of the module it was written in (``None`` when unknown)."""

    text: str
    home: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class MemberType:
    """Everything known about one member's type: its source text, runtime value and a fallback text."""

    kind: MemberKind
    source: SourceText | None = None
    runtime: Any = MISSING
    fallback: SourceText | None = None


def render_type(member: MemberType, ctx: StubContext, *, order: Sequence[Step] = ("source", "runtime", "fallback"),
                alias_only: bool = False, incomplete: bool = False) -> TypeText | None:
    """Render *member*'s type, trying each step of *order* in turn; *ctx* is left untouched.

    The source step keeps a parameter's, return's, attribute's, field's, variable's or alias value's text only when every name in it
    binds where it was written (text of an unknown home is taken unbound); for other kinds, or with
    *alias_only*, only when it also names an alias (see :func:`~stubpy.emit.annotations.source.aliased_type_text`). The fallback, like source text of an unknown home, is bound the
    same way but kept only when every name in it binds in the stub (see :func:`~._source_names.binds_in_stub`). The
    first non-empty text wins; an empty one is kept only when no later step gives text. In a module that imports
    ``cython``, its pure-mode types are first written as the Python types they convert to (``cython.int`` as ``int``).

    Parameters
    ----------
    member : MemberType
        The type to render.
    ctx : StubContext
        The stub being written; read, never changed. Pass the result to
        :func:`~stubpy.emit.typetext.accept` to record its imports.
    order : sequence of {"source", "runtime", "fallback"}, optional
        The steps to try, in order.
    alias_only : bool, optional
        Keep source text only when it names an alias.
    incomplete : bool, optional
        When the member has a written or runtime annotation and no step gives text, give ``Incomplete``
        (typeshed's "annotated, type unknown") instead of ``None``.

    Returns
    -------
    TypeText or None
        The text and its imports, or ``None`` when no step applies.

    Examples
    --------
    >>> ctx = StubContext()
    >>> member = MemberType(MemberKind.PARAM, source=SourceText("Union[int, str]"))
    >>> render_type(member, ctx).text
    'int | str'
    """
    member, supplied = _pure_cython(member, ctx)
    if not supplied:
        return _steps(member, ctx, order, alias_only, incomplete)
    with staged(ctx):
        for name in supplied:
            Binder(ctx).record_import(name, SUPPLIED[name], overwrite=False)
        found = _steps(member, ctx, order, alias_only, incomplete)
    if found is None:
        return None
    kept = root_names(found.text) or set()
    with staged(ctx) as stage:
        accept(found, ctx)
        for name in supplied & kept:
            Binder(ctx).record_import(name, SUPPLIED[name], overwrite=False)
    return stage.result(found.text)


def _pure_cython(member: MemberType, ctx: StubContext) -> tuple[MemberType, set[str]]:
    """*member* with the Cython pure-mode types of its texts as Python types, and the supplied names they use.

    Rewritten text no longer evaluates in its home, so it is bound through the module's imports instead.
    """
    aliases, names = cython_aliases(ctx), cython_names(ctx)
    if not aliases and not names:
        return member, set()
    supplied: set[str] = set()

    def mapped(text: SourceText | None) -> SourceText | None:
        nonlocal supplied
        if text is None:
            return None
        new, used = pure_cython_text(text.text, aliases, names)
        if new == text.text:
            return text
        supplied |= used
        return SourceText(new)

    source, fallback = mapped(member.source), mapped(member.fallback)
    if source is member.source and fallback is member.fallback:
        return member, supplied
    return replace(member, source=source, fallback=fallback), supplied


def _steps(member: MemberType, ctx: StubContext, order: Sequence[Step], alias_only: bool,
           incomplete: bool) -> TypeText | None:
    bound = member.kind in _BOUND_KINDS and not alias_only
    empty: TypeText | None = None
    for step in order:
        if step == "runtime":
            found = None if member.runtime is MISSING else _runtime(member.runtime, ctx)
        else:
            text = member.source if step == "source" else member.fallback
            if text is None or member.kind in _BOUND_KINDS and not is_type_expression(text.text):
                continue  # ``value: Validated(int)``: the run-time object (a handler) writes it
            if step == "fallback" or (bound and text.home is None):
                found = _unbound(text, ctx)
            else:
                found = _aliased(text, ctx, require_alias=not bound)
        if found is not None:
            found = qualify_shadowed(modern_type_text(found, ctx), ctx, module=step != "runtime", own=step == "fallback")
        if found is not None and found.text:
            return found
        empty = empty or found
    if incomplete and (member.source or member.runtime is not MISSING):
        with staged(ctx) as stage:
            Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
        return stage.result("Incomplete")
    return empty


def written_type(kind: MemberKind, text: str | None, ctx: StubContext) -> str:
    """Type *text* stubpy wrote itself or already checked, written into the stub with its imports recorded;
    ``""`` when a name in it does not bind in the stub.

    Examples
    --------
    >>> ctx = StubContext()
    >>> written_type(MemberKind.BASE, "Optional[int]", ctx), written_type(MemberKind.BASE, "Gone", ctx)
    ('int | None', '')
    """
    if not text:
        return ""
    member = MemberType(kind, fallback=SourceText(text))
    return accept(render_type(member, ctx, order=("fallback",)), ctx) or ""


def _aliased(source: SourceText, ctx: StubContext, *, require_alias: bool) -> TypeText | None:
    from ..annotations.source import aliased_type_text

    if not isinstance(source.home, dict):
        return None
    text = source.text if require_alias else style_text(source.text, ctx)
    found = aliased_type_text(text, source.home, ctx, require_alias=require_alias)
    return None if found is None else TypeText(style_text(found.text, ctx), found.imports)


def evaluated(text: str | None, home: Mapping[str, Any] | None) -> Any:
    """The value of annotation *text* evaluated in *home* (the module it was written in), else ``MISSING``.

    Examples
    --------
    >>> evaluated("int | None", {}), evaluated("Missing", {}) is MISSING
    (int | None, True)
    """
    if not text or not isinstance(home, dict):
        return MISSING
    try:
        return eval(text, dict(home))  # noqa: S307 - annotation text from the module's own source
    except Exception:
        return MISSING


def _unbound(source: SourceText, ctx: StubContext) -> TypeText | None:
    """*source* bound through the module's own imports; ``None`` when a name in it does not bind."""
    if not source.text:
        return None
    text = style_text(source.text, ctx)
    if not binds_in_stub(text, ctx):
        return None
    with staged(ctx) as stage:
        bind_own_imports(text, ctx)
        reached = reachable_chains(text, ctx.module_namespace or None, ctx)
    return stage.result(reached) if reached is not None else None


def _runtime(annotation: Any, ctx: StubContext) -> TypeText:
    from ..annotations.registry import render_annotation

    with staged(ctx) as stage:
        text = render_annotation(annotation, ctx)
        Binder(ctx).record_written(root_names(text) or ())
    return stage.result(text)
