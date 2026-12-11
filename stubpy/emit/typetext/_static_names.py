"""
Binding names written in another harvested module (no-import mode, or text from a foreign module): the imports
that make them valid in the stub being written.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

from stubpy.analysis import vfs
from stubpy.analysis.exports import static_all
from stubpy.analysis.origins import relative_module
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext

from ._binder import Binder, Binding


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


def _absolute(source: str, there: SourceModule) -> str:
    """The absolute name of module *source* as imported in *there* (``..io`` in ``drawlib.ops.x`` gives ``drawlib.io``)."""
    if not source.startswith("."):
        return source
    dots = len(source) - len(source.lstrip("."))
    base = there.package.split(".")
    base = base[: len(base) - (dots - 1)] if dots > 1 else base
    return ".".join(base + [source.lstrip(".")] if source.lstrip(".") else base)


def _home(name: str, there: SourceModule) -> str | None:
    """The absolute module *there* takes *name* from: its ``from`` import's module, or *there* when it defines
    *name*; ``None`` for a plain ``import`` or an unbound name."""
    imp = next((i for i in reversed(there.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        return _absolute(imp.module, there) if imp.module is not None else None
    return there.name if name in _local_names(there) else None


def _statement(name: str, there: SourceModule, ctx: StubContext, *, listed: bool = False) -> str | None:
    """Return an import statement binding *name* as the module *there* binds it; *listed* limits its own names to ``__all__``."""
    here = ctx.source_module
    sym = there.symbols
    imp = next((i for i in reversed(sym.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        if imp.module is None:
            return f"import {imp.name}" + (f" as {imp.asname}" if imp.asname else "")
        source = relative_module(_absolute(imp.module, there), here.name, here.is_package)
        alias = f" as {name}" if imp.name != name else ""
        return f"from {source} import {imp.name}{alias}"
    if name in _local_names(there) and not name.startswith("_") and (not listed or _listed(name, there)):
        return f"from {relative_module(there.name, here.name, here.is_package)} import {name}"
    return None


def name_bindings(names: list[str], there: SourceModule, ctx: StubContext, *,
                  listed: bool = False) -> dict[str, Binding] | None:
    """The binding of each of *names*, written in *there*, in the caller's stub, or ``None`` when one is unreachable."""
    binder = Binder(ctx)
    found: dict[str, Binding] = {}
    for name in names:
        bound = binder.bind(name, origin=there, listed=listed)
        if bound is None:
            return None
        found[name] = bound
    return found


def name_imports(names: list[str], there: SourceModule, ctx: StubContext, *,
                 listed: bool = False) -> dict[str, str] | None:
    """The imports (``{name: statement}``) binding *names*, written in *there*, in the caller's stub, or ``None``
    (also when a name would need another spelling: use :func:`name_bindings` and :func:`respelled`)."""
    found = name_bindings(names, there, ctx, listed=listed)
    if found is None or any(b.name != name for name, b in found.items()):
        return None
    return {name: b.statement for name, b in found.items() if b.statement is not None}


def respelled(text: str, bindings: dict[str, Binding]) -> str:
    """*text* with each name spelled as its binding (``TimeoutError`` as ``_errors.TimeoutError``).

    Examples
    --------
    >>> respelled("E | None", {"E": Binding("_errors.E", "from . import _errors")})
    '_errors.E | None'
    """
    renames = {name: b.name for name, b in bindings.items() if b.name != name}
    if not renames:
        return text
    tree = ast.parse(text, mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in renames:
            node.id = renames[node.id]
    return ast.unparse(tree)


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
            Binder(ctx).record_imports(found)
