"""
Binding the names of annotation text written in the module being stubbed to that module's own imports.
"""
from __future__ import annotations

import ast

from stubpy.state.context import StubContext

from ._binder import Binder


def root_names(text: str) -> set[str] | None:
    """The root names *text* uses (``np`` for ``np.ndarray``), or ``None`` when it does not parse.

    Examples
    --------
    >>> sorted(root_names("dict[str, np.ndarray] | tzinfo"))
    ['dict', 'np', 'str', 'tzinfo']
    """
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}


def bind_own_imports(text: str, ctx: StubContext | None) -> str:
    """Record the source's own import for every name in *text* it imports (``TYPE_CHECKING`` ones included).

    Returns *text* unchanged, for chaining. Names the source does not import are left to other rules (and
    to the last gate, which never lets an unbound name through).
    """
    if ctx is None or not ctx.import_map:
        return text
    for name in root_names(text) or ():
        stmt = ctx.import_map.get(name)
        if stmt is not None and not stmt.endswith("*") and name not in ctx.extra_imports:
            Binder(ctx).record_import(name, stmt)
    return text
