"""
Register the type aliases of imported sub-modules so stubs keep their names.
"""
from __future__ import annotations

import types as _builtin_types
from pathlib import Path
from typing import Any

from stubpy.state.context import AliasEntry, StubContext

from .exports import harvest_file


def _is_type_alias(obj: Any) -> bool:
    """Return ``True`` for PEP 604 unions and subscripted generics, not plain classes."""
    try:
        if obj is None or isinstance(obj, (_builtin_types.ModuleType, type)):
            return False
        return isinstance(obj, _builtin_types.UnionType) or bool(getattr(obj, "__args__", None))
    except Exception:
        return False


def _exported_names(module: _builtin_types.ModuleType) -> set[str] | None:
    """Names *module*'s stub exposes: its ``__all__``, else what it defines or re-exports (``X as X``); ``None``
    when its source cannot be read.

    A name the module merely imports is not in its stub, so ``mod.Name`` would not resolve there.
    """
    names = getattr(module, "__all__", None)
    if isinstance(names, (list, tuple)) and all(isinstance(n, str) for n in names):
        return set(names)
    path = getattr(module, "__file__", None)
    if not isinstance(path, str) or not path.endswith(".py"):
        return None
    symbols = harvest_file(Path(path))
    if symbols is None:
        return None
    plain_imports = {i.local for i in symbols.imports if i.asname != i.name}
    defined = ({c.name for c in symbols.classes} | {f.name for f in symbols.functions}
               | {v.name for v in symbols.variables} | {t.name for t in symbols.typevar_decls})
    return defined | {i.local for i in symbols.imports} - plain_imports


def build_alias_registry(
    module: _builtin_types.ModuleType,
    import_map: dict[str, str],
    ctx: StubContext,
) -> None:
    """Register the aliases of every public sub-module attribute of *module* in *ctx*.

    Each alias becomes ``<module_alias>.<Name>`` in ``ctx.alias_registry``; the
    sub-module's import statement is recorded in ``ctx.type_module_imports`` when
    it appears in *import_map*.

    Parameters
    ----------
    module : types.ModuleType or None
        The loaded module whose imported sub-modules are scanned; nothing happens
        when it is ``None`` (not imported).
    import_map : dict of str to str
        Local name to import statement for the module's imports.
    ctx : StubContext
        The run state that receives the registry entries.

    Examples
    --------
    >>> import types
    >>> from stubpy.state.context import StubContext
    >>> sub = types.ModuleType("sub")
    >>> sub.Number = int | float
    >>> mod = types.ModuleType("mod")
    >>> mod.sub = sub
    >>> ctx = StubContext()
    >>> build_alias_registry(mod, {"sub": "from pkg import sub"}, ctx)
    >>> [entry.alias_str for entry in ctx.alias_registry], ctx.type_module_imports
    (['sub.Number'], {'sub': 'from pkg import sub'})
    """
    if module is None:
        return
    for local_name, obj in list(vars(module).items()):
        if local_name.startswith("_"):
            continue
        if not isinstance(obj, _builtin_types.ModuleType):
            continue

        module_alias = local_name
        found_any = False

        try:
            members = list(vars(obj).items())
        except Exception:  # cffi libraries resolve every C symbol when their namespace is read
            continue
        exported = _exported_names(obj)
        for type_name, type_obj in members:
            if type_name.startswith("_") or (exported is not None and type_name not in exported):
                continue
            if _is_type_alias(type_obj):
                ctx.alias_registry.append(
                    AliasEntry(type_obj, f"{module_alias}.{type_name}")
                )
                found_any = True

        if found_any and local_name in import_map:
            ctx.type_module_imports[module_alias] = import_map[local_name]
