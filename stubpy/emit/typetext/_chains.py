"""
Dotted names through a module (``fmt.FormattersType``, ``pkg.sub.Cls``) made reachable in the stub being written.
"""
from __future__ import annotations

import ast
import importlib.machinery
import importlib.util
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
    if module is MISSING:  # bound only for type checkers (PIL's ``if TYPE_CHECKING: from . import ImageQt``)
        return _reach_static(node, ctx)
    if not isinstance(module, types.ModuleType):
        return True
    detour = False  # passed through a module the stub of the one before does not export
    for i, part in enumerate(parts):
        try:
            value = getattr(module, part, MISSING)
        except Exception:
            return True
        if isinstance(value, types.ModuleType) and value.__name__ == f"{module.__name__}.{part}":
            module = value
            continue
        exported = exports(module, part, ctx)
        if exported is False and i + 1 < len(parts) and isinstance(value, types.ModuleType):
            module, detour = value, True  # PIL's ``Image.core``: ``from . import _imaging as core``
            continue
        if detour:  # the stub cannot spell the chain: bind its last name from its home, else through that module
            if i + 1 < len(parts):
                return None
            return _bind_from(module, part, value, ctx) or _through_module(module, part)
        if exported is False:
            if i + 1 < len(parts):
                return None
            return _bind_from(module, part, value, ctx)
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
    module = index.import_from(here, _imported_name(imp, root))
    if module is None:
        return True
    top, detour = module, False
    for i, part in enumerate(parts):
        sub = index.import_from(module, f"{module.name}.{part}")
        if sub is not None and sub.name == f"{module.name}.{part}":
            module = sub
            continue
        exported = _source_exports(module, part, ctx)
        if exported is False and i + 1 < len(parts) and (bound := _imported_module(module, part, index)) is not None:
            module, detour = bound, True  # PIL's ``Image.core``: ``from . import _imaging as core``
            continue
        if exported is False and i + 2 == len(parts) and (dotted := _module_import(module, part)) is not None:
            return _through_module(dotted, parts[-1])  # a module no source shows (an extension): imported itself
        if detour or exported is False:
            return Binder(ctx).bind(part, origin=module) if i + 1 == len(parts) else None
        break
    else:
        return True
    if module is not top and imp.module is None and imp.asname is None and imp.name == root:
        Binder(ctx).record_import(module.name, f"import {module.name}")
    return True


def _bind_from(module: types.ModuleType, name: str, value: Any, ctx: StubContext) -> Binding | None:
    """*name* bound from *module*: its live *value*, or, when only type checkers see it (``TYPE_CHECKING``, a hand
    stub beside an extension), as the module's source or stub binds it."""
    if value is not MISSING:
        return Binder(ctx).bind(name, value, vars(module))
    there = harvested_source(module, ctx)
    return Binder(ctx).bind(name, origin=there) if there is not None else None


def _through_module(module: types.ModuleType | str, name: str) -> Binding:
    """``_imaging.PixelAccess`` with ``from PIL import _imaging``: *name* reached through *module* imported itself."""
    package, _, last = (module if isinstance(module, str) else module.__name__).rpartition(".")
    return Binding(f"{last}.{name}", f"from {package} import {last}" if package else f"import {last}")


def _module_import(there: Any, name: str) -> str | None:
    """The absolute name of the module *there* binds as *name* with ``from pkg import mod as name``, else ``None``."""
    imp = next((i for i in reversed(there.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is None or imp.module is None:
        return None
    package = there.name if there.path.name == "__init__.py" else there.name.rpartition(".")[0]
    try:
        module = importlib.util.resolve_name(imp.module, package) if imp.module.startswith(".") else imp.module
    except (ImportError, ValueError):
        return None
    home = there.path.parent.joinpath(*module.split(".")[package.count(".") + 1:]) if module.startswith(package) else None
    names = [f"{imp.name}{suffix}" for suffix in (*importlib.machinery.EXTENSION_SUFFIXES, ".pyi")]
    found = home is not None and any((home / n).is_file() for n in names)
    return f"{module}.{imp.name}" if found else None  # a file beside the source, never imported to find out


def _imported_name(imp: Any, local: str) -> str:
    """The dotted name import *imp* binds as *local*: ``.sub`` for ``from . import sub``, ``pkg.mod.X`` for
    ``from pkg.mod import X``, ``pkg`` for ``import pkg.mod``."""
    if imp.module is None:
        return local if imp.asname is None else imp.name
    return f"{imp.module}{imp.name}" if imp.module.endswith(".") else f"{imp.module}.{imp.name}"


def _imported_module(there: Any, name: str, index: Any) -> Any:
    """The harvested module *there* imports as *name* (``from . import _imaging as core``), else ``None``."""
    imp = next((i for i in reversed(there.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is None:
        return None
    found = index.import_from(there, _imported_name(imp, name))
    return found if found is not None and found.name.rpartition(".")[2] == imp.name.rpartition(".")[2] else None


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
    if names is not None and name in names or name in (there.symbols.all_exports or ()):
        return True  # listed; a literal entry counts even when the rest of ``__all__`` is built at run time
    return any(i.local == name and (i.asname == i.name or i.module is None) for i in there.symbols.imports)
