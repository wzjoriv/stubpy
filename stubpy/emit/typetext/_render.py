"""
One member's type, from its source text, runtime value and fallback, rendered as a :class:`TypeText`.
"""
from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from stubpy.state.context import StubContext

from ._binder import MISSING, Binder
from ._source_names import bind_own_imports, root_names
from ._text import TypeText, staged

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


@dataclass(frozen=True)
class SourceText:
    """Annotation text as written, and the namespace of the module it was written in (``None`` when unknown)."""

    text: str
    home: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class MemberType:
    """Everything known about one member's type: its source text, runtime value and a fallback text.

    ``scope`` names the class members that shadow builtins or imports where the type is written.
    """

    kind: MemberKind
    source: SourceText | None = None
    runtime: Any = MISSING
    fallback: SourceText | None = None
    scope: frozenset[str] = frozenset()


def render_type(member: MemberType, ctx: StubContext, *, order: Sequence[Step] = ("source", "runtime", "fallback"),
                accept_unbound: bool = False) -> TypeText | None:
    """Render *member*'s type, trying each step of *order* in turn; *ctx* is left untouched.

    The source step keeps the text only when it names an alias the stub can bind (see
    :func:`~stubpy.emit.annotations.source.aliased_type_text`), or, with *accept_unbound*, always, binding
    each name through the module's own imports. The fallback is taken like an unbound source text. The
    first non-empty text wins; an empty one is kept only when no later step gives text.

    Parameters
    ----------
    member : MemberType
        The type to render.
    ctx : StubContext
        The stub being written; read, never changed. Pass the result to
        :func:`~stubpy.emit.typetext.accept` to record its imports.
    order : sequence of {"source", "runtime", "fallback"}, optional
        The steps to try, in order.
    accept_unbound : bool, optional
        Keep source text whose names may not bind (today's bare-text behaviour).

    Returns
    -------
    TypeText or None
        The text and its imports, or ``None`` when no step applies.

    Examples
    --------
    >>> ctx = StubContext()
    >>> member = MemberType(MemberKind.PARAM, source=SourceText("Union[int, str]"))
    >>> render_type(member, ctx, accept_unbound=True).text
    'int | str'
    """
    empty: TypeText | None = None
    for step in order:
        if step == "runtime":
            found = None if member.runtime is MISSING else _runtime(member.runtime, ctx)
        else:
            text = member.source if step == "source" else member.fallback
            if text is None:
                continue
            found = _unbound(text, ctx) if step == "fallback" or accept_unbound else _aliased(text, ctx)
        if found is not None and found.text:
            return found
        empty = empty or found
    return empty


def _aliased(source: SourceText, ctx: StubContext) -> TypeText | None:
    from ..annotations.source import aliased_type_text

    if not isinstance(source.home, dict):
        return None
    return aliased_type_text(source.text, source.home, ctx)


def _unbound(source: SourceText, ctx: StubContext) -> TypeText | None:
    from ..annotations.style import restyle

    if not source.text:
        return None
    with staged(ctx) as stage:
        text = bind_own_imports(restyle(source.text, getattr(ctx.config, "union_style", "modern") == "modern"), ctx)
    return stage.result(text)


def _runtime(annotation: Any, ctx: StubContext) -> TypeText:
    from ..annotations.registry import render_annotation

    with staged(ctx) as stage:
        text = render_annotation(annotation, ctx)
        Binder(ctx).record_written(root_names(text) or ())
    return stage.result(text)
