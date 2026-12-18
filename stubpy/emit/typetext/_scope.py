"""
The scope type text is written in: names the module or the class being written binds that shadow a builtin type or
an import, so the Binder spells those as ``builtins.X`` or ``_module.X`` there.
"""
from __future__ import annotations

import io
import tokenize
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from stubpy.state.context import StubContext

from ._binder import SHADOWED, Binder
from ._source_names import root_names
from ._text import TypeText, staged


@contextmanager
def module_scope(ctx: StubContext) -> Iterator[None]:
    """Write the module's stub with the names its symbol table defines, other than classes, in scope."""
    table = ctx.symbol_table
    names = frozenset(s.name for s in table if type(s).__name__ != "ClassSymbol") if table is not None else frozenset()
    token = SHADOWED.set((ctx, names, frozenset()))
    try:
        yield
    finally:
        SHADOWED.reset(token)


@contextmanager
def class_scope(members: Iterable[str], ctx: StubContext | None) -> Iterator[None]:
    """Write a class body with its *members* in scope (a nested class does not see its outer class's)."""
    outer = SHADOWED.get()
    module = outer[1] if outer is not None and outer[0] is ctx else frozenset()
    token = SHADOWED.set((ctx, module, frozenset(members))) if ctx is not None else None
    try:
        yield
    finally:
        if token is not None:
            SHADOWED.reset(token)


def shadowed_names(ctx: StubContext) -> frozenset[str]:
    """The names the module or the class being written binds."""
    scope = SHADOWED.get()
    return scope[1] | scope[2] if scope is not None and scope[0] is ctx else frozenset()


def qualify_shadowed(found: TypeText, ctx: StubContext) -> TypeText:
    """*found* with each name the scope shadows spelled as :meth:`Binder.bind_shadowed` binds it."""
    names = shadowed_names(ctx)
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
