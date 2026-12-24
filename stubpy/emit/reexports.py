"""
Re-exported imports: the ``from .x import Name as Name`` lines of a module's public surface.
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

from stubpy._constants import TARGET_MODULE_PREFIX
from stubpy._names import hidden
from stubpy.analysis.exports import harvest_file, public_home, star_bound_names
from stubpy.analysis.harvest.models import ASTSymbols, ImportInfo
from stubpy.analysis.origins import imported_from, origin_of, relative_module
from stubpy.emit.typetext import exports
from stubpy.resolve.static import origin
from stubpy.resolve.static import public_home as static_public_home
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


def _is_exported(imp: ImportInfo, ctx: StubContext, is_package: bool, package: str | None = None) -> bool:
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
    return is_package and imp.module is not None and (imp.module.startswith(".") or _inside(imp.module, package))


def _inside(module: str, package: str | None) -> bool:
    """True when *module* is *package* itself or one of its submodules: the absolute spelling of a relative import
    (networkx's ``from networkx.classes import coreviews`` in ``networkx/classes/__init__.py``)."""
    return bool(package) and (module == package or module.startswith(f"{package}."))


def _render(imp: ImportInfo) -> str:
    if imp.module is None:
        if imp.asname:
            return f"import {imp.name} as {imp.asname}"
        return f"import {imp.name}" if "." in imp.name else f"import {imp.name} as {imp.name}"
    return f"from {imp.module} import {imp.name} as {imp.local}"


def _module_alias(imp: ImportInfo, ctx: StubContext) -> str | None:
    """``import a.b as name`` for ``from m import name`` when *m* binds *name* as a module alias (``import
    pandas.testing as tm``): a stub never exports such an alias, so the re-export imports the module itself."""
    index, here = ctx.source_index, ctx.source_module
    if imp.module is None or index is None or here is None:
        return None
    owner = index.import_from(here, imp.module)
    if owner is None:
        return None
    alias = next((i for i in reversed(owner.symbols.imports)
                  if i.module is None and i.asname == imp.name and not i.branch), None)
    return f"import {alias.name} as {imp.local}" if alias is not None else None


def reexport_lines(ast_symbols: ASTSymbols, ctx: StubContext, is_package: bool = False,
                   package: str | None = None) -> list[str]:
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
    package : str, optional
        The package's dotted name, so its absolute imports of itself count as relative. Defaults to None.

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
    untaken = {i for i, imp in enumerate(ast_symbols.imports)
               if imp.name == "*" and not imp.branch and _untaken_star(imp, defined, ctx, is_package)}
    starred_at = {i: _star_names(imp, defined, ctx) for i, imp in enumerate(ast_symbols.imports)
                  if imp.name == "*" and imp.module != "__future__" and not imp.branch and i not in untaken}
    last_binding: dict[str, int] = {}
    for i, imp in enumerate(ast_symbols.imports):
        if imp.module != "__future__" and not imp.branch and i not in untaken:
            last_binding.update(dict.fromkeys(starred_at.get(i) or () if imp.name == "*" else [imp.local], i))
    for i, imp in enumerate(ast_symbols.imports):
        if imp.module == "__future__" or imp.branch or i in untaken:
            continue
        if imp.name != "*" and last_binding[imp.local] != i:
            continue
        if imp.name == "*":
            names = starred_at[i]
            if names is None:
                line = f"from {imp.module} import *"
            else:
                public = names is ctx.star_public.get(imp.module or "")
                for name in names:
                    if name in defined or name in seen or name.startswith("__") or last_binding[name] != i:
                        continue
                    seen.add(name)
                    if ctx.all_exports is None or not ctx.config.respect_all or name in ctx.all_exports:
                        lines.append(_star_line(imp.module or "", name, public, ctx, is_package))
                continue
        elif imp.local in defined or imp.local in seen or not _is_exported(imp, ctx, is_package, package):
            continue
        else:
            line = _module_alias(imp, ctx) or _render(imp)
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


def _untaken_star(imp: ImportInfo, defined: set[str], ctx: StubContext, is_package: bool) -> bool:
    """True when the live module holds none of the objects ``from m import *`` would give the names it shares with
    *m*, or *m* was never imported: the star is in a branch that did not run (numba.cuda's ``if
    config.ENABLE_CUDASIM: from .simulator_init import *`` / ``else: from .device_init import *``), so writing it
    would rebind those names to the wrong ones."""
    namespace = ctx.module_namespace
    resolved = _resolved(imp.module or "", ctx, is_package) if namespace else None
    if resolved is None:
        return False
    star = sys.modules.get(resolved)
    if star is None:  # importing the module would have imported it, if it is loaded under its own name
        return ctx.module_name in sys.modules
    listed = getattr(star, "__all__", None)
    names = listed if isinstance(listed, (list, tuple)) else [n for n in vars(star) if not n.startswith("_")]
    shared = [n for n in names if isinstance(n, str) and n not in defined and n in namespace and hasattr(star, n)]
    return bool(shared) and not any(namespace[n] is getattr(star, n) for n in shared)


def _star_names(imp: ImportInfo, defined: set[str], ctx: StubContext) -> list[str] | None:
    """The names ``from m import *`` is written out as, or ``None`` to keep the star."""
    names = ctx.star_exports.get(imp.module or "")
    public = ctx.star_public.get(imp.module or "")
    if names is None and public is not None and defined.intersection(public):
        names = public  # the stub redefines some of them: name the rest instead of a star
    return names


def _star_line(module: str, name: str, public: bool, ctx: StubContext, is_package: bool) -> str:
    """The re-export of *name*, which ``from module import *`` binds: from *module*, or from where it is defined
    when *module* (without ``__all__``, so its stub does not re-export its own imports) only imports it."""
    if public and not ctx.module_namespace:
        return _static_star_line(module, name, ctx, is_package) or f"from {module} import {name} as {name}"
    star = _resolved(module, ctx, is_package) if public and ctx.module_namespace else None
    value = getattr(sys.modules.get(star or ""), name, None)
    if isinstance(value, types.ModuleType) and value.__name__ != f"{star}.{name}" and _identifiers(value.__name__):
        return f"import {value.__name__} as {name}"
    origin = origin_of(star, name) if star is not None else None
    if star is not None and (origin is None or origin[0] == star):
        origin = _defined_at(star, name)  # bound by a star import of its own, or defined there
    if origin is None or origin[0] == star or origin[0].startswith(TARGET_MODULE_PREFIX) or not _identifiers(origin[0]):
        return f"from {module} import {name} as {name}"
    home, there = origin
    if any(p.startswith("_") for p in home.split(".")):
        home = _public_star_home(star, name, home, there)
    if _feeds_back(home, there, ctx):
        return f"from {module} import {name} as {name}"
    return f"from {relative_module(home, ctx.module_name, is_package)} import {there} as {name}"


def _public_star_home(star: str, name: str, home: str, there: str) -> str:
    """A public module for *name*, which *star* binds and the private *home* defines as *there*: the module
    *star* imports it from when that one is public and binds the same object, else :func:`public_home`."""
    value = getattr(sys.modules.get(star), name, None)
    source = imported_from(star, name)
    if source is not None and source[1] == there and not any(p.startswith("_") for p in source[0].split(".")) \
            and value is not None and getattr(sys.modules.get(source[0]), there, None) is value:
        return source[0]
    return public_home(home, there, value)


def _static_star_line(module: str, name: str, ctx: StubContext, is_package: bool) -> str | None:
    """:func:`_star_line` from source only: *name* that *module* only imports, from where it is defined."""
    index, current = ctx.source_index, getattr(ctx, "source_module", None)
    star = index.import_from(current, module) if index is not None and current is not None else None
    if star is None or star.path == current.path:
        return None
    imp = next((i for i in reversed(star.symbols.imports)
                if i.local == name and i.name != "*" and not i.branch), None)
    if imp is None:
        return None
    if imp.module is None:
        return f"import {imp.name} as {name}" if _identifiers(imp.name) else None
    defining = origin(index, star, name)
    if defining is not None and defining.name != star.name:
        home = defining.name
        if any(p.startswith("_") for p in home.split(".")):
            home = static_public_home(index, defining, imp.name, ctx.module_name)
    else:
        home = _resolved_from(imp.module, star.package)
    if home is None or not _identifiers(home):
        return None
    return f"from {relative_module(home, ctx.module_name, is_package)} import {imp.name} as {name}"


def _resolved_from(module: str, package: str) -> str | None:
    try:
        return importlib.util.resolve_name(module, package) if module.startswith(".") else module
    except (ImportError, ValueError):
        return None


def _identifiers(dotted: str) -> bool:
    return all(p.isidentifier() for p in dotted.split("."))


def _defined_at(module: str, name: str) -> tuple[str, str] | None:
    """``(home, name)`` for a class or function *module* binds by a star import, from its ``__module__``."""
    obj = getattr(sys.modules.get(module), name, None)
    home = getattr(obj, "__module__", None)
    if obj is None or not isinstance(home, str) or getattr(sys.modules.get(home), name, None) is not obj:
        return None
    return home, name


def _resolved(module: str, ctx: StubContext, is_package: bool) -> str | None:
    """The absolute name of *module*, as the module being written imports it."""
    if not module.startswith("."):
        return module
    package = ctx.module_name if is_package else ctx.module_name.rpartition(".")[0]
    try:
        return importlib.util.resolve_name(module, package)
    except (ImportError, ValueError):
        return None


def _runtime_reexport(name: str, ctx: StubContext, is_package: bool) -> str | None:
    """``from home import name as name`` for a class or function ``__all__`` lists that the module only receives at
    run time (zmq.backend fills ``globals()`` from the selected backend); ``None`` when it has no importable home.

    The home is the object's ``__module__``, else a module this one imports that binds the same object under *name*
    (a ufunc has no ``__module__``). A home whose stub does not bind the name is skipped, and so is one that gets the
    name from this module, as importing it back would be a cycle.
    """
    obj = ctx.module_namespace.get(name) if ctx.module_namespace else None
    if obj is None or not (isinstance(obj, type) or callable(obj)):
        return None
    own = getattr(obj, "__module__", None)
    if own == ctx.module_name:
        return None
    homes = [own] if isinstance(own, str) else []
    homes += [m.__name__ for m in ctx.module_namespace.values() if isinstance(m, types.ModuleType)]
    home = next((h for h in homes if h != ctx.module_name and getattr(sys.modules.get(h), name, None) is obj
                 and exports(sys.modules[h], name, ctx) is not False and not _feeds_back(h, name, ctx)), None)
    if home is None or home.startswith(TARGET_MODULE_PREFIX) or not _identifiers(home):
        return None
    return f"from {relative_module(home, ctx.module_name, is_package)} import {name} as {name}"


def _feeds_back(home: str, name: str, ctx: StubContext) -> bool:
    """True when *home* gets *name* from the module being written: its imports lead here, or it is a package above
    this module whose source does not define the name (a package re-exports its submodules)."""
    here = ctx.module_name
    found = origin_of(home, name)
    if found is not None and found[0] == here:
        return True
    if not here.startswith(home + "."):
        return False
    file = getattr(sys.modules.get(home), "__file__", None)
    symbols = harvest_file(Path(file)) if isinstance(file, str) and file.endswith(".py") else None
    if symbols is None:
        return True
    return name not in {d.name for group in (symbols.classes, symbols.functions, symbols.variables) for d in group}
