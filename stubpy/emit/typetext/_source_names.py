"""
Binding the names of annotation text written in the module being stubbed to that module's own imports.
"""
from __future__ import annotations

import ast
import builtins
from collections.abc import Iterable

from stubpy.state.context import StubContext

from ._binder import OUTER_IMPORTS, Binder
from ._style import style_text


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


def own_text(text: str, ctx: StubContext, *, styled: bool = True) -> str:
    """*text* (with ``union_style`` applied, unless not *styled*) bound through the module's own imports.

    Examples
    --------
    >>> own_text("Optional[int]", None)
    'int | None'
    """
    return bind_own_imports(style_text(text, ctx) if styled else text, ctx)


def type_param_names(params: Iterable[str]) -> frozenset[str]:
    """The names PEP 695 type parameters (as source text) bind.

    Examples
    --------
    >>> sorted(type_param_names(["T: int", "*Ts", "**P"]))
    ['P', 'T', 'Ts']
    """
    return frozenset(p.lstrip("*").split(":")[0].split("=")[0].strip() for p in params)


def module_type_params(ctx: StubContext) -> frozenset[str]:
    """The PEP 695 type parameter names of every ``def``, ``class`` and ``type`` statement of the module being
    stubbed: the stub writes each where it is declared, or lowers it to a ``TypeVar`` it declares."""
    symbols = getattr(ctx.source_module, "symbols", None)
    if symbols is None:
        return frozenset()
    found: list[str] = []
    classes = list(symbols.classes)
    found += (p for f in symbols.functions for p in f.type_params)
    found += (p for d in symbols.typevar_decls for p in d.type_params)
    while classes:
        cls = classes.pop()
        found += cls.type_params
        found += (p for m in cls.methods for p in m.type_params)
        classes += cls.classes
    return type_param_names(found)


def binds_in_stub(text: str, ctx: StubContext) -> bool:
    """True when every root name of *text* is reachable in the stub *ctx* writes; nothing is recorded.

    A name is reachable when it is a builtin, defined by the stub (a module variable the
    stub leaves out is not), already imported,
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
    known = {root.split(".")[0] for imports in imported for root in imports}  # ``numpy.typing`` binds ``numpy``
    params: frozenset[str] | None = None

    def type_param(name: str) -> bool:
        nonlocal params
        if params is None:
            params = module_type_params(ctx)
        return name in params

    from ..variables import omitted_variable

    def defined(name: str) -> bool:
        found = table.get(name, hidden=True) if table is not None else None
        return found is not None and not omitted_variable(found, ctx)

    return all(hasattr(builtins, name) or name in known or type_param(name) or defined(name)
               or binder._written(name) is not None for name in names)
