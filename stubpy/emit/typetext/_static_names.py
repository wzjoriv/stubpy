"""
Binding names written in another harvested module (no-import mode, or text from a foreign module): the imports
that make them valid in the stub being written.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from stubpy.analysis import vfs
from stubpy.analysis.exports import static_all
from stubpy.analysis.origins import relative_module
from stubpy.resolve.static import SourceModule, origin, public_home
from stubpy.state.context import StubContext

from ._binder import Binder, Binding, is_imported
from ._reexported import through_reexports

_WORD_RE = re.compile(r"\b[A-Za-z_]\w*\b")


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


def _defined_texts(module: SourceModule) -> dict[str, list[str]]:
    """Each name *module* defines, with the type texts its stub entry writes (annotations, bases, values)."""
    sym = module.symbols
    found: dict[str, list[str]] = {}

    def functions(fns: list) -> list[str]:
        return [t for f in fns if not f.name.startswith("_") or f.name.endswith("__")
                for t in [*f.raw_arg_annotations.values(), f.raw_return_annotation] if t]

    for c in sym.classes:
        found.setdefault(c.name, []).extend(
            [*c.bases, *functions(c.methods), *(a.annotation_str for a in c.attributes if a.annotation_str)])
    for f in sym.functions:
        found.setdefault(f.name, []).extend(functions([f]))
    for v in sym.variables:
        found.setdefault(v.name, []).extend(t for t in (v.annotation_str, v.value_repr) if t)
    for t in sym.typevar_decls:
        found.setdefault(t.name, []).append(t.source_str)
    return found


def stub_defines(name: str, there: SourceModule, ctx: StubContext, *, listed: bool = False) -> bool:
    """True when the stub of *there* will define *name*: a public name (in ``__all__`` when *listed*), or a private
    one it keeps (``include_private``, imported by a sibling module, or named by a kept definition, as the emitter
    promotes it).

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> from stubpy.state.context import StubContext
    >>> src = "class _B: ...\\nclass _C: ...\\ndef f(b: _B) -> None: ..."
    >>> there = SourceModule(Path("n/m.py"), "n.m", ast_harvest(src))
    >>> ctx = StubContext(source_module=SourceModule(Path("n/k.py"), "n.k", ast_harvest("")))
    >>> stub_defines("_B", there, ctx), stub_defines("_C", there, ctx)
    (True, False)
    """
    texts = _defined_texts(there)
    if name not in texts:
        return False
    if not name.startswith("_"):
        return not listed or _listed(name, there)
    here = ctx.source_module
    if here is None or there.name.split(".")[0] != here.name.split(".")[0]:
        return False  # another package's private name: its stub is not part of this run
    if getattr(ctx.config, "include_private", False):
        return True
    requested = ctx.source_index.requested.get(there.path, set()) if ctx.source_index is not None else set()
    kept = {n for n in texts if not n.startswith("_") and _listed(n, there) or n in requested}
    todo = list(kept)
    while todo:
        for word in {w for text in texts[todo.pop()] for w in _WORD_RE.findall(text)}:
            if word in texts and word not in kept:
                kept.add(word)
                todo.append(word)
    return name in kept


def _home(name: str, there: SourceModule) -> str | None:
    """The absolute module *there* takes *name* from: its ``from`` import's module, or *there* when it defines
    *name*; ``None`` for a plain ``import`` or an unbound name."""
    imp = next((i for i in reversed(there.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        return _absolute(imp.module, there) if imp.module is not None else None
    return there.name if name in _local_names(there) else None


def _statement(name: str, there: SourceModule, ctx: StubContext, *, listed: bool = False) -> str | None:
    """Return an import statement binding *name* as the module *there* binds it by its own import or definition
    (star imports are :func:`_star_statement`); *listed* limits its own names to ``__all__``."""
    here = ctx.source_module
    sym = there.symbols
    imp = next((i for i in reversed(sym.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        if imp.module is None:
            return f"import {imp.name}" + (f" as {imp.asname}" if imp.asname else "")
        source = relative_module(_home_of(imp.name, there, ctx, imp.module), here.name, here.is_package)
        alias = f" as {name}" if imp.name != name else ""
        return through_reexports(f"from {source} import {imp.name}{alias}", ctx)
    if stub_defines(name, there, ctx, listed=listed):
        return f"from {relative_module(_home_of(name, there, ctx), here.name, here.is_package)} import {name}"
    return None


def _home_of(name: str, there: SourceModule, ctx: StubContext, module: str | None = None) -> str:
    """The absolute module to import *name* from: *there* (or its import *module*), or the public module of the run
    re-exporting it (see :func:`~stubpy.resolve.static.public_home`)."""
    index, written = ctx.source_index, there.name if module is None else _absolute(module, there)
    owner = there if module is None or index is None else index.import_from(there, module)
    defining = origin(index, owner, name) if owner is not None and index is not None else None
    if defining is None:
        return written
    home = public_home(index, defining, name, ctx.source_module.name)
    private = lambda m: any(p.startswith("_") for p in m.split("."))  # noqa: E731
    return home if home != defining.name or private(written) and not private(home) else written


def _star_statement(name: str, there: SourceModule, ctx: StubContext, seen: set[str]) -> str | None:
    """The import of *name* when *there* binds it by ``from x import *``: by name, as ``x`` binds it."""
    if ctx.source_index is None or name.startswith("_"):
        return None
    for imp in reversed(there.symbols.imports):
        target = ctx.source_index.import_from(there, imp.module) if imp.name == "*" and imp.module else None
        if target is None or target.name in seen or not _listed(name, target):
            continue
        seen.add(target.name)
        stmt = _statement(name, target, ctx, listed=True) or _star_statement(name, target, ctx, set(seen))
        if stmt is not None:
            return stmt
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
        if is_imported(name, ctx):
            continue
        found = name_imports([name], there, ctx)
        if found:
            Binder(ctx).record_imports(found)
