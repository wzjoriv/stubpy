"""
Re-exported imports: the ``from .x import Name as Name`` lines of a module's public surface.
"""
from __future__ import annotations

import sys

from stubpy._constants import TARGET_MODULE_PREFIX
from stubpy._names import hidden
from stubpy.analysis.exports import star_bound_names
from stubpy.analysis.harvest.models import ASTSymbols, ImportInfo
from stubpy.analysis.origins import relative_module
from stubpy.state.context import StubContext


def _defined_names(ast_symbols: ASTSymbols, ctx: StubContext) -> set[str]:
    """Return the names the stub defines itself: the symbol table, else every harvested definition."""
    if ctx.symbol_table is not None:
        return set(ctx.symbol_table.all_names())
    return (
        {c.name for c in ast_symbols.classes}
        | {f.name for f in ast_symbols.functions}
        | {v.name for v in ast_symbols.variables}
        | {t.name for t in ast_symbols.typevar_decls}
    )


def _is_exported(imp: ImportInfo, ctx: StubContext, is_package: bool) -> bool:
    """Return ``True`` when the imported name is part of the module's public surface."""
    local = imp.local
    if local in ctx.requested_names:
        return True
    if imp.asname == imp.name and not hidden(local, ctx.config):
        return True
    if ctx.all_exports is not None and ctx.config.respect_all:
        return local in ctx.all_exports
    if hidden(local, ctx.config):
        return False
    return is_package and imp.module is not None and imp.module.startswith(".")


def _render(imp: ImportInfo) -> str:
    if imp.module is None:
        if imp.asname:
            return f"import {imp.name} as {imp.asname}"
        return f"import {imp.name}" if "." in imp.name else f"import {imp.name} as {imp.name}"
    return f"from {imp.module} import {imp.name} as {imp.local}"


def reexport_lines(ast_symbols: ASTSymbols, ctx: StubContext, is_package: bool = False) -> list[str]:
    """Return the import lines that re-export names from the module's stub.

    A name is re-exported when another module of the run imports it from this one
    (``from .compat import Mapping``), when ``__all__`` lists it, when it is imported as
    itself (``from .m import f as f``, the explicit re-export form), or, without
    ``__all__``, when a package ``__init__`` imports it relatively. A star
    import from a module that declares ``__all__`` becomes one re-export
    per name (``ctx.star_exports``); other star imports are kept. Names the
    module also defines are skipped, and only the last import of a name counts
    (``from . import f`` then ``from .f import f`` binds the function), so
    ``try: from fast import f / except ImportError: def f(): ...`` keeps
    one definition.

    Parameters
    ----------
    ast_symbols : ASTSymbols
        The harvested symbols of the module.
    ctx : StubContext
        The current run context.
    is_package : bool, optional
        Whether the module is a package ``__init__``. Defaults to False.

    Returns
    -------
    list of str
        The import lines, without duplicates.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> syms = ast_harvest("from .core import Canvas")
    >>> reexport_lines(syms, StubContext(), is_package=True)
    ['from .core import Canvas as Canvas']
    """
    defined = _defined_names(ast_symbols, ctx)
    lines: list[str] = []
    seen: set[str] = set()
    last_binding = {imp.local: i for i, imp in enumerate(ast_symbols.imports)
                    if imp.name != "*" and imp.module != "__future__" and not imp.branch}
    for i, imp in enumerate(ast_symbols.imports):
        if imp.module == "__future__" or imp.branch:
            continue
        if imp.name != "*" and last_binding[imp.local] != i:
            continue
        if imp.name == "*":
            names = ctx.star_exports.get(imp.module or "")
            public = ctx.star_public.get(imp.module or "")
            if names is None and public is not None and defined.intersection(public):
                names = public  # the stub redefines some of them: name the rest instead of a star
            if names is None:
                line = f"from {imp.module} import *"
            else:
                for name in names:
                    if name in defined or name in seen or name.startswith("__"):
                        continue
                    seen.add(name)
                    if ctx.all_exports is None or not ctx.config.respect_all or name in ctx.all_exports:
                        lines.append(f"from {imp.module} import {name} as {name}")
                continue
        elif imp.local in defined or imp.local in seen or not _is_exported(imp, ctx, is_package):
            continue
        else:
            line = _render(imp)
            seen.add(imp.local)
        if line not in lines:
            lines.append(line)
    imported = {imp.local for imp in ast_symbols.imports}
    module = sys.modules.get(ctx.module_name) if ctx.module_namespace else None
    starred = star_bound_names(module, ast_symbols) if module is not None else set()
    for name in ctx.all_order:
        if name in defined or name in seen or name in imported or name in starred:
            continue
        line = _runtime_reexport(name, ctx, is_package)
        if line is not None and line not in lines:
            lines.append(line)
    return lines


def _runtime_reexport(name: str, ctx: StubContext, is_package: bool) -> str | None:
    """``from home import name as name`` for a class or function ``__all__`` lists that the module only receives at
    run time (zmq.backend fills ``globals()`` from the selected backend); ``None`` when it has no importable home."""
    obj = ctx.module_namespace.get(name) if ctx.module_namespace else None
    if obj is None or not (isinstance(obj, type) or callable(obj)):
        return None
    home = getattr(obj, "__module__", None)
    module = sys.modules.get(home) if isinstance(home, str) else None
    if module is None or home == ctx.module_name or getattr(module, name, None) is not obj:
        return None
    if home.startswith(TARGET_MODULE_PREFIX) or not all(p.isidentifier() for p in home.split(".")):
        return None
    return f"from {relative_module(home, ctx.module_name, is_package)} import {name} as {name}"
