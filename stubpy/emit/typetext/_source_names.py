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
    """Record the import every name in *text*, written into the stub, needs: the source's own import of it
    (``TYPE_CHECKING`` ones included), else the home stubpy supplies it from (see :meth:`Binder.record_written`).

    Returns *text* unchanged, for chaining. Other names are left to other rules (and to the last gate, which
    never lets an unbound name through).
    """
    if ctx is not None:
        Binder(ctx).record_written(root_names(text.strip().lstrip("@")) or ())
    return text
