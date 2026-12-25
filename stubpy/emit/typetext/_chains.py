"""
Dotted names through a module (``fmt.FormattersType``, ``pkg.sub.Cls``) made reachable in the stub being written.
"""
from __future__ import annotations

import ast
import types
from typing import Any

from stubpy.analysis.exports import runtime_all, static_all
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext

from ._binder import MISSING, Binder, Binding, harvested_source


def reachable_chains(text: str, namespace: dict[str, Any] | None, ctx: StubContext) -> str | None:
    """*text* with each dotted name through a module spelled as the stub reaches it; ``None`` when one cannot be.

    A stub only exports what it defines, lists in ``__all__`` or imports as ``X as X``, so a name the module merely
    imports is bound from its own home instead. A submodule reached as an attribute is imported itself
    (``import pkg.sub``), and another package's private name, which no stub promises, is refused. Without
    *namespace* (no-import mode) the modules are the run's harvested sources.
    """
    if "." not in text:
        return text  # no dotted name to respell
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return text
    binder = Binder(ctx)
    changed = False

    class Respell(ast.NodeTransformer):
        failed = False

        def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
            found = _reach(node, namespace, ctx) if namespace is not None else _reach_static(node, ctx)
            if found is None:
                self.failed = True
                return node
            if found is True:
                return node
            nonlocal changed
            changed = True
            binder.record(found)
            return ast.copy_location(ast.Name(found.name, ast.Load()), node)

    respell = Respell()
    tree = respell.visit(tree)
    if respell.failed:
        return None
    return ast.unparse(tree) if changed else text


def _chain(node: ast.Attribute) -> tuple[str, list[str]] | None:
    parts: list[str] = []
    cur: ast.expr = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    return (cur.id, parts[::-1]) if isinstance(cur, ast.Name) else None


def _reach(node: ast.Attribute, namespace: dict[str, Any], ctx: StubContext) -> Binding | bool | None:
    """``True`` when *node* is reachable as written, a :class:`Binding` to write instead, else ``None``."""
    chain = _chain(node)
    if chain is None:
        return True
    root, parts = chain
    module = namespace.get(root, MISSING)
    if not isinstance(module, types.ModuleType):
        return True
    for i, part in enumerate(parts):
        try:
            value = getattr(module, part, MISSING)
        except Exception:
            return True
        if isinstance(value, types.ModuleType) and value.__name__ == f"{module.__name__}.{part}":
            module = value
            continue
        exported = exports(module, part, ctx)
        if exported is False:
            if i + 1 < len(parts):
                return None
            if value is MISSING:  # bound only for type checkers (``TYPE_CHECKING``): bind it as the source does
                there = harvested_source(module, ctx)
                return Binder(ctx).bind(part, origin=there) if there is not None else None
            return Binder(ctx).bind(part, value, vars(module))
        break
    else:
        return True
    if module is not namespace[root] and ctx.import_map.get(root) == f"import {root}":
        Binder(ctx).record_import(module.__name__, f"import {module.__name__}")
    return True


def _reach_static(node: ast.Attribute, ctx: StubContext) -> Binding | bool | None:
    """:func:`_reach` from the harvested sources alone."""
    chain, here, index = _chain(node), ctx.source_module, ctx.source_index
    if chain is None or here is None or index is None:
        return True
    root, parts = chain
    imp = next((i for i in reversed(here.symbols.imports) if i.local == root and i.name != "*"), None)
    if imp is None:
        return True
    dotted = (root if imp.asname is None else imp.name) if imp.module is None else f"{imp.module}.{imp.name}"
    module = index.import_from(here, dotted)
    if module is None:
        return True
    top = module
    for i, part in enumerate(parts):
        sub = index.import_from(module, f"{module.name}.{part}")
        if sub is not None and sub.name == f"{module.name}.{part}":
            module = sub
            continue
        if _source_exports(module, part, ctx) is False:
            return Binder(ctx).bind(part, origin=module) if i + 1 == len(parts) else None
        break
    else:
        return True
    if module is not top and imp.module is None and imp.asname is None and imp.name == root:
        Binder(ctx).record_import(module.name, f"import {module.name}")
    return True


def exports(module: types.ModuleType, name: str, ctx: StubContext) -> bool | None:
    """Whether the stub of *module* binds *name* for importers; ``None`` when that stub is not part of the run.

    Another package's private name is refused, since no stub promises it; a module with no file (a submodule an
    extension builds, pyo3's ``_rust.exceptions``) is unknown, since the stub beside its extension may declare it."""
    there = harvested_source(module, ctx)
    if there is None:
        private = name.startswith("_") and not name.endswith("__")
        return False if private and isinstance(getattr(module, "__file__", None), str) else None
    names = runtime_all(module)
    return True if names is not None and name in names else _source_exports(there, name, ctx)


def _source_exports(there: SourceModule, name: str, ctx: StubContext) -> bool:
    from ._static_names import stub_defines

    if stub_defines(name, there, ctx):
        return True
    names = static_all(there.path, there.symbols)
    if names is not None and name in names:
        return True
    return any(i.local == name and (i.asname == i.name or i.module is None) for i in there.symbols.imports)
