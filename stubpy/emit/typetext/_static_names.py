"""
Binding names written in another harvested module (no-import mode, or text from a foreign module): the imports
that make them valid in the stub being written.
"""
from __future__ import annotations

import builtins
import sys
from pathlib import Path

from stubpy._constants import TYPING_BACKPORTS, TYPING_CANDIDATES
from stubpy.analysis import vfs
from stubpy.analysis.exports import static_all
from stubpy.analysis.origins import relative_module
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext


def _local_names(module: SourceModule) -> set[str]:
    sym = module.symbols
    return (
        {c.name for c in sym.classes} | {f.name for f in sym.functions} | {v.name for v in sym.variables}
        | {t.name for t in sym.typevar_decls} | {i.local for i in sym.imports}
    )


def _listed(name: str, module: SourceModule) -> bool:
    """True when *module* has no ``__all__`` or lists *name* in it."""
    names = static_all(module.path, module.symbols)
    return names is None or name in names


def _statement(name: str, there: SourceModule, ctx: StubContext, *, listed: bool = False) -> str | None:
    """Return an import statement binding *name* as the module *there* binds it; *listed* limits its own names to ``__all__``."""
    here = ctx.source_module
    sym = there.symbols
    imp = next((i for i in reversed(sym.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        if imp.module is None:
            return f"import {imp.name}" + (f" as {imp.asname}" if imp.asname else "")
        source = imp.module
        if source.startswith("."):
            dots = len(source) - len(source.lstrip("."))
            base = there.package.split(".")
            base = base[: len(base) - (dots - 1)] if dots > 1 else base
            source = ".".join(base + [source.lstrip(".")] if source.lstrip(".") else base)
            source = relative_module(source, here.name, here.is_package)
        alias = f" as {name}" if imp.name != name else ""
        return f"from {source} import {imp.name}{alias}"
    if name in _local_names(there) and not name.startswith("_") and (not listed or _listed(name, there)):
        return f"from {relative_module(there.name, here.name, here.is_package)} import {name}"
    return None


def name_imports(names: list[str], there: SourceModule, ctx: StubContext, *,
                 listed: bool = False) -> dict[str, str] | None:
    """The imports (``{name: statement}``) binding *names*, written in *there*, in the caller's stub, or ``None``."""
    local = _local_names(ctx.source_module)
    needed: dict[str, str] = {}
    for name in names:
        if hasattr(builtins, name) or name in TYPING_CANDIDATES or name in TYPING_BACKPORTS:
            continue
        if name in local:
            stmt = ctx.import_map.get(name)
            if stmt is not None:
                needed[name] = stmt
            continue
        stmt = _statement(name, there, ctx, listed=listed)
        if stmt is None:
            return None
        needed[name] = stmt
    return needed


def written_in(owner: object, ctx: StubContext) -> SourceModule | None:
    """The harvested module whose source holds *owner* (a function, or a class), when that is not the module
    being stubbed."""
    if ctx.source_index is None or ctx.source_module is None:
        return None
    code = getattr(owner, "__code__", None)
    if code is not None:
        if getattr(owner, "__globals__", None) is ctx.module_namespace:
            return None
        file = getattr(code, "co_filename", None)
    else:
        module = sys.modules.get(getattr(owner, "__module__", None) or "")
        if module is None or module.__name__ == ctx.module_name:
            return None
        file = getattr(module, "__file__", None)
    if not file or not vfs.is_file(Path(file)):
        return None
    there = ctx.source_index.module_at(Path(file))
    return there if there is not ctx.source_module else None


def bind_written_in(text: str, owner: object, ctx: StubContext) -> None:
    """Record, name by name, the imports *owner*'s module uses for the names in *text* (``TYPE_CHECKING`` ones too).

    Best effort: a name that module does not import is left alone (another rule, or the last gate, handles it).
    """
    there = written_in(owner, ctx)
    if there is None:
        return
    from ._source_names import root_names

    for name in sorted(root_names(text) or ()):
        if name in ctx.extra_imports:
            continue
        found = name_imports([name], there, ctx)
        if found:
            ctx.extra_imports.update(found)
