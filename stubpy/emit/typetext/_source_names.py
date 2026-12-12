"""
Binding the names of annotation text written in the module being stubbed to that module's own imports.
"""
from __future__ import annotations

import ast
import builtins
from collections.abc import Iterable

from stubpy.state.context import StubContext

from ._binder import OUTER_IMPORTS, Binder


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


def binds_in_stub(text: str, ctx: StubContext, scope: Iterable[str] = ()) -> bool:
    """True when every root name of *text* is reachable in the stub *ctx* writes; nothing is recorded.

    A name is reachable when it is a builtin, in *scope* (class members), defined by the stub, already imported,
    or bound by the source's own imports or stubpy's supplied homes (see :meth:`Binder.record_written`). A star
    import makes every name count; text that does not parse never binds.

    Examples
    --------
    >>> ctx = StubContext()
    >>> binds_in_stub("list[Callable[..., int]] | None", ctx), binds_in_stub("Gone | int", ctx)
    (True, False)
    """
    names = root_names(text)
    if names is None:
        return False
    if any(statement.endswith("*") for statement in ctx.import_map.values()):
        return True
    table, binder = ctx.symbol_table, Binder(ctx)
    imported = [ctx.extra_imports, *(imports for c, imports in OUTER_IMPORTS.get() if c is ctx)]
    known = set(scope) | {root.split(".")[0] for imports in imported for root in imports}  # ``numpy.typing`` binds ``numpy``
    return all(hasattr(builtins, name) or name in known
               or (table is not None and table.get(name, hidden=True) is not None) or binder._written(name) is not None
               for name in names)
