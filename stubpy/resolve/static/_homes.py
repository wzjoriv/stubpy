"""
The public module a stub imports a harvested class or function from, read from source only.
"""
from __future__ import annotations

import itertools

from stubpy.analysis import vfs
from stubpy.analysis.exports import static_all, static_public_names

from .index import SourceIndex, SourceModule

_MAX_HOPS = 8


def _private(module: str) -> bool:
    return any(part.startswith("_") for part in module.split("."))


def _defines(module: SourceModule, name: str) -> bool:
    sym = module.symbols
    return any(name in {d.name for d in group} for group in (sym.classes, sym.functions, sym.variables, sym.typevar_decls))


def origin(index: SourceIndex, module: SourceModule, name: str, _hops: int = 0) -> SourceModule | None:
    """The harvested module defining what *module* binds as *name*, through its imports and star imports.

    Examples
    --------
    >>> from pathlib import Path
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> origin(SourceIndex(), SourceModule(Path("m.py"), "m", ast_harvest("class A: ...")), "A").name
    'm'
    """
    if _defines(module, name):
        return module
    if _hops > _MAX_HOPS:
        return None
    imp = next((i for i in reversed(module.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        target = index.import_from(module, imp.module) if imp.module is not None and not imp.branch else None
        return origin(index, target, imp.name, _hops + 1) if target is not None else None
    for imp in module.symbols.imports:
        target = index.import_from(module, imp.module) if imp.name == "*" and imp.module else None
        if target is not None and name in (static_all(target.path, target.symbols)
                                           or static_public_names(module.path, imp.module) or []):
            found = origin(index, target, name, _hops + 1)
            if found is not None:
                return found
    return None


def _exports(module: SourceModule, name: str) -> bool:
    """True when the stub of *module* exports *name*: listed in ``__all__``, else a public name of a package or
    an ``X as X`` import."""
    names = static_all(module.path, module.symbols)
    if names is not None:
        return name in names
    if name.startswith("_"):
        return False
    return module.is_package or any(i.local == name and i.asname == i.name for i in module.symbols.imports)


def public_home(index: SourceIndex, defining: SourceModule, name: str, here: str) -> str:
    """The module the stub of *here* imports *name*, defined in *defining*, from.

    The shortest public ancestor package of *defining* that exports the same *name*; else *defining* itself when
    it is public; else the public module of the run nearest to *defining* that exports it. Neither *here* nor a
    package containing it is chosen, and nothing is imported.

    Examples
    --------
    >>> from pathlib import Path
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> public_home(SourceIndex(), SourceModule(Path("m.py"), "m", ast_harvest("class A: ...")), "A", "n")
    'm'
    """
    ancestors, others = _candidates(index, defining, name)
    found = next((m for m in ancestors if m != here and not here.startswith(m + ".")), None)
    if found is not None:
        return found
    if not _private(defining.name):
        return defining.name
    return next((m for m in others if m != here), defining.name)


def _candidates(index: SourceIndex, defining: SourceModule, name: str) -> tuple[list[str], list[str]]:
    """The public ancestor packages of *defining* re-exporting *name*, shortest first, and the public modules of the
    run re-exporting it, nearest to *defining* first; cached on *index* until it harvests more modules."""
    key = (defining.path, name, len(index._by_path))
    cached = index.homes.get(key)
    if cached is not None:
        return cached

    def reexports(module: SourceModule | None) -> bool:
        return (module is not None and module.name != defining.name and not _private(module.name)
                and _exports(module, name) and origin(index, module, name) is defining)

    folder, ancestors = defining.path.parent, []
    if defining.is_package:
        folder = folder.parent
    while vfs.is_file(folder / "__init__.py"):
        ancestors.insert(0, index.module_at(folder / "__init__.py"))
        folder = folder.parent
    parts = defining.name.split(".")
    shared = lambda m: len(list(itertools.takewhile(lambda p: p[0] == p[1], zip(m.split("."), parts, strict=False))))  # noqa: E731
    others = [] if not _private(defining.name) else sorted(
        (m.name for m in index.modules() if m.name.split(".")[0] == parts[0] and reexports(m)),
        key=lambda m: (-shared(m), len(m), m))
    found = index.homes[key] = ([m.name for m in ancestors if reexports(m)], others)
    return found
