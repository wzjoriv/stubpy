"""
Deprecated ``typing`` aliases in type text written in their modern forms (``List`` to ``list``, ...).
"""
from __future__ import annotations

import io
import tokenize
from collections.abc import Callable, Iterable

from stubpy._constants import TYPING_MOVED
from stubpy.emit._constants import TYPING_RENAMES
from stubpy.state.context import StubContext

from ._binder import _SUPPLIED_HOMES, Binder, _defined_here
from ._source_names import root_names
from ._text import TypeText, staged

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})


def rewrite_typing_names(text: str, from_typing: Callable[[str], bool]) -> tuple[str, set[str]]:
    """Return type *text* with deprecated ``typing`` aliases replaced, and the names written in their place.

    ``List`` / ``typing.List`` become ``list`` (likewise ``Dict``, ``Set``, ``FrozenSet``, ``Tuple``,
    ``Type``), ``ContextManager`` becomes ``AbstractContextManager``, and ``typing.Callable`` /
    ``typing.Pattern`` and friends lose their ``typing.`` prefix. A bare name is replaced only where
    *from_typing* says it means the ``typing`` alias. Attributes of other modules and strings are left alone.

    Parameters
    ----------
    text : str
        A type expression.
    from_typing : callable
        Takes a bare name; true when it means the ``typing`` alias where *text* is written.

    Returns
    -------
    tuple of (str, set of str)
        The rewritten text (*text* itself when it cannot be tokenised) and the names written.

    Examples
    --------
    >>> text, written = rewrite_typing_names("typing.Callable[[List[int]], 'Dict']", lambda name: True)
    >>> text, sorted(written)
    ("Callable[[list[int]], 'Dict']", ['Callable', 'list'])
    >>> rewrite_typing_names("List[int]", lambda name: False)
    ('List[int]', set())
    """
    names = TYPING_RENAMES.keys() | TYPING_MOVED
    if not any(n in text for n in names):
        return text, set()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text, set()
    edits: list[tuple[tuple[int, int], tuple[int, int], str]] = []
    for i, tok in enumerate(tokens):
        if tok.type != tokenize.NAME or tok.string not in names:
            continue
        attribute = i > 0 and tokens[i - 1].string == "."
        dotted = attribute and i >= 2 and tokens[i - 2].string in _TYPING_MODULES
        if attribute and not dotted or not dotted and not from_typing(tok.string):
            continue
        start = tokens[i - 2].start if dotted else tok.start
        edits.append((start, tok.end, TYPING_RENAMES.get(tok.string, tok.string)))
    lines = text.splitlines(keepends=True)
    for (srow, scol), (erow, ecol), new in reversed(edits):
        if srow == erow:
            lines[srow - 1] = lines[srow - 1][:scol] + new + lines[srow - 1][ecol:]
    return "".join(lines), {new for _, _, new in edits}


def modern_type_text(found: TypeText, scope: Iterable[str], ctx: StubContext) -> TypeText:
    """*found* with its deprecated ``typing`` aliases in their modern spelling, rebound: an import only the old
    spelling needed is dropped, and the modern names' are recorded.

    A bare name means the ``typing`` alias when *found* binds it from ``typing``, or, unbound there, when
    neither the class members in *scope*, the module, nor an import from elsewhere claims it.
    """
    scope = frozenset(scope)

    def from_typing(name: str) -> bool:
        stmt = found.imports.get(name)
        if stmt is None:
            if name in scope or (name in _SUPPLIED_HOMES and _defined_here(name, ctx)):
                return False
            stmt = ctx.import_map.get(name)
        return stmt is None or stmt.split()[1] in _TYPING_MODULES

    text, written = rewrite_typing_names(found.text, from_typing)
    if text == found.text:
        return found
    kept = root_names(text) or set()
    with staged(ctx) as stage:
        binder = Binder(ctx)
        if found.replay:
            for root, binding, overwrite in found.replay:
                if root in kept:
                    binder._keep(root, binding, overwrite)
        else:
            binder.record_imports({root: stmt for root, stmt in found.imports.items() if root in kept})
        binder.record_written(written & kept)
    return stage.result(text)
