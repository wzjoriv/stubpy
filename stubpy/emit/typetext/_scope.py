"""
The scope type text is written in: names the module or the class being written binds that shadow a builtin type or
an import, so the Binder spells those as ``builtins.X`` or under an import alias there.
"""
from __future__ import annotations

import builtins
import io
import re
import tokenize
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from stubpy._names import hidden, member_key
from stubpy.state.context import StubContext

from ._binder import _BUILTIN_TYPES, SHADOWED, Binder, Binding
from ._source_names import root_names
from ._text import TypeText, staged


@contextmanager
def module_scope(ctx: StubContext) -> Iterator[None]:
    """Write the module's stub with the names its symbol table defines in scope: other than the classes its source
    defines, whose names its text means; a class only the run time binds (numpy's ``bool``) the text never means."""
    table = ctx.symbol_table
    names = frozenset(s.name for s in table if type(s).__name__ != "ClassSymbol" or s.ast_info is None) \
        if table is not None else frozenset()
    token = SHADOWED.set((ctx, names, frozenset()))
    try:
        yield
    finally:
        SHADOWED.reset(token)


NESTED: ContextVar[tuple[StubContext, dict[str, str]] | None] = ContextVar("stubpy_nested", default=None)
OWNER: ContextVar[tuple[StubContext, str] | None] = ContextVar("stubpy_owner", default=None)


@contextmanager
def class_scope(members: Iterable[str], ctx: StubContext | None, nested: dict[str, str] | None = None,
                owner: str = "") -> Iterator[None]:
    """Write a class body with its *members* in scope (a nested class does not see its outer class's).

    *nested* maps the names of the class's own nested classes to their dotted names in the module
    (``Ctx`` -> ``Renderer.Ctx``), which :func:`nested_qualified` writes in the body's annotations. *owner* is the
    class's dotted name in its module, whose used private members :func:`hidden_member` keeps.
    """
    outer = SHADOWED.get()
    module = outer[1] if outer is not None and outer[0] is ctx else frozenset()
    token = SHADOWED.set((ctx, module, frozenset(members))) if ctx is not None else None
    inner = NESTED.set((ctx, dict(nested or {}))) if ctx is not None else None
    named = OWNER.set((ctx, owner)) if ctx is not None else None
    try:
        yield
    finally:
        if named is not None:
            OWNER.reset(named)
        if inner is not None:
            NESTED.reset(inner)
        if token is not None:
            SHADOWED.reset(token)


def hidden_member(name: str, ctx: StubContext) -> bool:
    """True when member *name* of the class being written is left out: private, and no other module of the run
    reads it (``keep_used_private``).

    Examples
    --------
    >>> ctx = StubContext(requested_names={"Registry:_add"})
    >>> with class_scope((), ctx, owner="Registry"):
    ...     hidden_member("_add", ctx), hidden_member("_other", ctx), hidden_member("add", ctx)
    (False, True, False)
    """
    if not hidden(name, ctx.config):
        return False
    scope = OWNER.get()
    return scope is None or scope[0] is not ctx or member_key(scope[1], name) not in ctx.requested_names


def nested_qualified(text: str | None, ctx: StubContext) -> str | None:
    """*text* with each bare name of a nested class of the class being written spelled by its dotted name in the
    module (``cache: _Cache`` -> ``cache: Renderer._Cache``), so it binds like any module-level name."""
    scope = NESTED.get()
    if not text or scope is None or scope[0] is not ctx or not scope[1] or not any(n in text for n in scope[1]):
        return text
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text
    lines = text.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    swaps, previous = [], ""
    for tok in tokens:
        if tok.type == tokenize.NAME and tok.string in scope[1] and previous != ".":
            swaps.append((starts[tok.start[0] - 1] + tok.start[1], starts[tok.end[0] - 1] + tok.end[1], tok.string))
        if tok.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT):
            previous = tok.string
    for start, end, name in reversed(swaps):
        text = text[:start] + scope[1][name] + text[end:]
    return text


def nested_bare(text: str, ctx: StubContext) -> str:
    """*text* with the dotted names :func:`nested_qualified` wrote spelled bare again, for an annotation in the class
    body itself: there the bare name is the nested class, while mypy may not resolve the class's own name yet
    (``comparator_factory: type[Comparator]`` above ``class Comparator``)."""
    scope = NESTED.get()
    if not text or scope is None or scope[0] is not ctx:
        return text
    for name, dotted in scope[1].items():
        if dotted in text:
            text = re.sub(rf"(?<![\w.]){re.escape(dotted)}(?![\w])", name, text)
    return text


def shadowed_names(ctx: StubContext) -> frozenset[str]:
    """The names the module or the class being written binds."""
    scope = SHADOWED.get()
    return scope[1] | scope[2] if scope is not None and scope[0] is ctx else frozenset()


def _member_names(ctx: StubContext) -> frozenset[str]:
    scope = SHADOWED.get()
    return scope[2] if scope is not None and scope[0] is ctx else frozenset()


def rebound_builtins(ctx: StubContext) -> frozenset[str]:
    """The builtin type names the module binds to something else, by a star import too (numpy's numeric:
    ``from .numerictypes import *`` brings ``numpy.bool``)."""
    namespace = ctx.module_namespace
    if not namespace:
        return frozenset()
    return frozenset(n for n in _BUILTIN_TYPES if n in namespace and namespace[n] is not getattr(builtins, n))


def qualify_shadowed(found: TypeText, ctx: StubContext, *, module: bool = True, own: bool = False) -> TypeText:
    """*found* with each name the scope shadows spelled as :meth:`Binder.bind_shadowed` binds it; only the class
    members' unless *module* (text bound from a runtime object, whose module-level shadowing the binder saw).
    Text stubpy wrote itself (*own*: a default's type) means the builtin wherever the module rebinds its name."""
    names = shadowed_names(ctx) if module else _member_names(ctx)
    rebound = rebound_builtins(ctx) if own else frozenset()
    names = names | rebound
    if not names or not any(n in found.text for n in names):
        return found
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(found.text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return found
    binder = Binder(ctx)
    edits = []
    for i, tok in enumerate(tokens):
        if tok.type != tokenize.NAME or tok.string not in names or i and tokens[i - 1].string == ".":
            continue
        binding = binder.bind_shadowed(tok.string)
        if binding is None and tok.string in rebound:
            binding = Binding(f"builtins.{tok.string}", "import builtins")
        if binding is not None:
            edits.append((tok, binding))
    if not edits:
        return found
    lines = found.text.splitlines(keepends=True)
    for tok, binding in reversed(edits):
        (row, col), (_, end) = tok.start, tok.end
        lines[row - 1] = lines[row - 1][:col] + binding.name + lines[row - 1][end:]
    text = "".join(lines)
    kept = root_names(text) or set()
    with staged(ctx) as stage:
        if found.replay:
            for root, binding, overwrite in found.replay:
                if root in kept:
                    binder._keep(root, binding, overwrite)
        else:
            binder.record_imports({root: stmt for root, stmt in found.imports.items() if root in kept})
        for _, binding in edits:
            binder.record(binding, overwrite=False)
    return stage.result(text)
