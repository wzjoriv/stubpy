"""
The Binder's one rule order: each rule binds a name, refuses it, or passes it to the next rule.
"""
from __future__ import annotations

import builtins
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Any

from stubpy._constants import TARGET_MODULE_PREFIX, TYPING_BACKPORTS, TYPING_CANDIDATES
from stubpy.analysis.exports import public_home
from stubpy.analysis.origins import relative_module
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext

from ._binder import (
    _STANDARD_HOMES,
    _TYPING_HOMES,
    MISSING,
    Binding,
    _exported,
    aliases_typing_form,
    harvested_source,
)
from ._reexported import through_reexports

if TYPE_CHECKING:
    from ._binder import Binder

NEXT: Any = object()


@dataclass
class Known:
    """What is known about one name to bind: at runtime the object and the namespace it was written in; without
    importing, the harvested module it was written in; for a class object, its qualified name and public home.

    Examples
    --------
    >>> Known("int", int, {}).static
    False
    """

    name: str
    obj: Any = MISSING
    origin: dict[str, Any] | SourceModule = field(default_factory=dict)
    listed: bool = False
    qualname: str | None = None
    home: str | None = None

    @property
    def static(self) -> bool:
        """True when only the harvested source is known (no-import mode)."""
        return isinstance(self.origin, SourceModule)

    @cached_property
    def rebound(self) -> bool:
        """True when the harvested source binds the name itself, so a builtin or ``typing`` name is not meant."""
        assert isinstance(self.origin, SourceModule)
        return _rebound(self.name, self.origin)

    def shadowed(self, ctx: StubContext) -> bool:
        """True when the module being written (the scope) binds the runtime name to another object."""
        if self.qualname is not None or self.static:
            return False
        here = ctx.module_namespace.get(self.name, MISSING)
        return here is not MISSING and here is not self.obj


def walk(binder: Binder, known: Known) -> Binding | None:
    """Return the first rule's answer for *known*; ``None`` when no rule makes it reachable."""
    for rule in RULES:
        found = rule(binder, known)
        if found is not NEXT:
            return found  # type: ignore[no-any-return]
    return None


def _builtin(b: Binder, k: Known) -> Any:
    if k.qualname is not None:
        if k.home != "builtins":
            return NEXT
        return _builtins_qualified(k.qualname, k.obj, b) or b.bind_builtin(k.obj)
    if k.static:
        if k.rebound or not hasattr(builtins, k.name):
            return NEXT
        return _builtins_qualified(k.name, getattr(builtins, k.name), b) or Binding(k.name)
    if k.obj is MISSING or getattr(builtins, k.name, MISSING) is not k.obj:
        return NEXT
    return _builtins_qualified(k.name, k.obj, b) or Binding(k.name)


def _builtins_qualified(name: str, obj: Any, b: Binder) -> Binding | None:
    """``builtins.name`` when the module being written binds *name* to something else (numpy's numerictypes
    binds ``bool`` to ``numpy.bool``)."""
    ctx = b.ctx
    if ctx is None:
        return None
    here = ctx.module_namespace.get(name, obj)
    return Binding(f"builtins.{name}", "import builtins") if here is not obj else None


def _typing_name(b: Binder, k: Known) -> Any:
    if k.qualname is not None or (k.name not in TYPING_CANDIDATES and k.name not in TYPING_BACKPORTS):
        return NEXT
    if k.static:
        meant = not k.rebound
    elif k.obj is MISSING:
        meant = isinstance(k.origin, dict) and k.name not in k.origin
    else:
        meant = getattr(k.obj, "__module__", "") in _TYPING_HOMES
    if not meant:
        return NEXT
    home = b.typing_home_over_local(k.name)
    return Binding(f"{home}.{k.name}", f"import {home}") if home is not None else Binding(k.name, b._written(k.name))


def _defined_here(b: Binder, k: Known) -> Any:
    ctx = _ctx(b)
    if k.qualname is not None:
        if k.home == ctx.module_name or ctx.module_namespace.get(k.name) is k.obj and _defined_in_source(k.name, ctx):
            return Binding(k.qualname)
        return NEXT
    if isinstance(k.origin, SourceModule):
        if _static_here(k.name, k.origin, ctx) is not True:
            return NEXT
        stmt = ctx.import_map.get(k.name)
        return Binding(k.name, through_reexports(stmt, ctx) if stmt is not None else None)
    here = ctx.module_namespace.get(k.name, MISSING)
    same = here is k.obj and here is not MISSING
    if (here is MISSING or same) and (k.origin is ctx.module_namespace or same):
        stmt = ctx.import_map.get(k.name)
        if stmt is None and here is MISSING:
            return None
        if stmt is None and _star_only(k.name, ctx):
            return NEXT  # a star import binds only what the other stub exports: import the name itself
        if stmt is None or stmt.endswith("*"):
            return Binding(k.name)
        return Binding(k.name, through_reexports(stmt, ctx))
    return NEXT


def _dropped_private(b: Binder, k: Known) -> Any:
    if k.qualname is None or k.home is None or not k.name.startswith("_"):
        return NEXT
    there = harvested_source(sys.modules.get(k.home), _ctx(b))
    if there is None:
        return NEXT
    from ._static_names import stub_defines

    return NEXT if stub_defines(k.name, there, _ctx(b)) else None


def _shadowed(b: Binder, k: Known) -> Any:
    ctx = _ctx(b)
    if k.qualname is not None:
        assert k.home is not None
        local = ctx.module_namespace.get(k.name)
        shadowed = local is not None and local is not k.obj and getattr(local, "__module__", None) == ctx.module_name
        return b._module_qualified(k.home, k.qualname) if shadowed and _identifiers(k.home) else NEXT
    if isinstance(k.origin, SourceModule):
        home = _static_here(k.name, k.origin, ctx)
        return b._module_qualified(home, k.name, ctx.source_module) if isinstance(home, str) else NEXT
    return None if k.shadowed(ctx) and k.origin is ctx.module_namespace else NEXT


def _class_object(b: Binder, k: Known) -> Any:
    if k.qualname is not None or k.static or not isinstance(k.obj, type) or aliases_typing_form(k.name, k.obj):
        return NEXT
    found = b.bind_object(k.obj)
    return found if found is not None and (found.name != k.name) == k.shadowed(_ctx(b)) else None


def _star_bound(b: Binder, k: Known) -> Any:
    if k.qualname is not None or not isinstance(k.origin, dict) or k.shadowed(_ctx(b)):
        return NEXT
    found = b._star_bound(k.name, k.origin.get("__name__"))
    return found if found is not None else NEXT


def _imported(b: Binder, k: Known) -> Any:
    ctx = _ctx(b)
    if k.qualname is not None:
        return _class_import(k, ctx)
    if isinstance(k.origin, SourceModule):
        from ._static_names import _statement

        stmt = _statement(k.name, k.origin, ctx, listed=k.listed)
        return Binding(k.name, stmt) if stmt is not None else NEXT
    from stubpy.analysis.origins import origin_of

    module_name = k.origin.get("__name__")
    origin = origin_of(module_name, k.name) if isinstance(module_name, str) else None
    if origin is None or not _exported(*origin, ctx):
        return None
    if k.shadowed(ctx):
        return b._module_qualified(*origin) if _identifiers(origin[0]) else None
    target, there = origin
    defined = getattr(sys.modules.get(target), "__dict__", {}).get(there, MISSING)
    if defined is not MISSING:
        target = public_home(target, there, defined, ctx.module_name)
    source = relative_module(target, ctx.module_name, "__path__" in ctx.module_namespace)
    stmt = f"from {source} import {there}" + (f" as {k.name}" if there != k.name else "")
    return Binding(k.name, through_reexports(stmt, ctx))


def _static_star(b: Binder, k: Known) -> Any:
    if not isinstance(k.origin, SourceModule):
        return NEXT
    from ._static_names import _star_statement

    stmt = _star_statement(k.name, k.origin, _ctx(b), {k.origin.name})
    return Binding(k.name, stmt) if stmt is not None else None


RULES: tuple[Callable[[Binder, Known], Any], ...] = (
    _builtin, _typing_name, _defined_here, _dropped_private, _shadowed, _class_object, _star_bound, _imported,
    _static_star,
)


def _class_import(k: Known, ctx: StubContext) -> Binding | None:
    """The source's own import of a class object's head, else an import from its public home."""
    import types

    assert k.qualname is not None and k.home is not None
    head, qualname, module = k.name, k.qualname, k.home
    stmt = ctx.import_map.get(head)
    if stmt is not None and not stmt.endswith("*"):
        bound = ctx.module_namespace.get(head) if ctx.module_namespace else None
        if isinstance(bound, types.ModuleType) and bound is not k.obj and getattr(bound, "__name__", None) == module:
            return Binding(f"{head}.{qualname}", stmt)
        return Binding(qualname, stmt)
    if module.startswith(TARGET_MODULE_PREFIX) or module == "__main__" or not _identifiers(module):
        return None
    source = relative_module(module, ctx.module_name, "__path__" in ctx.module_namespace)
    return Binding(qualname, f"from {source} import {head}")


def _static_here(name: str, there: SourceModule, ctx: StubContext) -> bool | str | None:
    """For a name the harvested current module defines: ``True`` when it means the same as where it was written,
    else the module to qualify it by (``_errors``); ``None`` when the current module does not define it, or has no
    source (a compiled module whose ``.pyx`` names a ``cimport``-only type)."""
    from ._static_names import _home, _local_names

    here = ctx.source_module
    if here is None or name not in _local_names(here):
        return None
    home = _home(name, there)
    if there.name == here.name or home is None or home == _home(name, here) or not _identifiers(home):
        return True
    return home


def _star_only(name: str, ctx: StubContext) -> bool:
    """True when the module's source binds *name* only through a star import."""
    from ._static_names import _local_names

    here = ctx.source_module
    return "*" in ctx.import_map and here is not None and name not in _local_names(here)


def _ctx(b: Binder) -> StubContext:
    assert b.ctx is not None
    return b.ctx


def _identifiers(module: str) -> bool:
    return all(part.isidentifier() for part in module.split("."))


def _rebound(name: str, module: SourceModule) -> bool:
    """True when *module*'s source binds *name* to its own definition or an import from a non-standard module, so
    a builtin or ``typing`` name of that spelling is not what it means (``from .errors import TimeoutError``)."""
    from ._static_names import _local_names

    imp = next((i for i in reversed(module.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        return imp.module is None or (imp.module.split(".")[0] not in _STANDARD_HOMES | {"builtins"})
    return name in _local_names(module)


def _defined_in_source(name: str, ctx: StubContext) -> bool:
    """True when the module's stub defines class *name* (its ``__module__`` may name a public package).

    A ``Name = module.Class`` alias counts: the stub writes it, so *name* is bound there.
    """
    table = ctx.symbol_table
    sym = table.get(name) if table is not None else None
    if sym is None and table is not None:
        hidden = table.get(name, hidden=True)
        sym = hidden if type(hidden).__name__ == "VariableSymbol" else None
    info = getattr(sym, "ast_info", None)
    if type(sym).__name__ == "ClassSymbol" and (info is not None or sym.live_type is not None):
        return True  # without ``ast_info``: a class only the run time binds here, which the stub writes
    if sym is None or info is None:
        return False
    if type(sym).__name__ != "VariableSymbol":
        return False
    module = ctx.source_module
    values = [v.value_repr for v in module.symbols.variables if v.name == name] if module is not None else []
    return any(_dotted_name(v) for v in [getattr(info, "value_repr", None), *values])


def _dotted_name(value: str | None) -> bool:
    return value is not None and "." in value and all(part.isidentifier() for part in value.split("."))
