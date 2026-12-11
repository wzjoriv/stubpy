"""
The reachability engine: how one name, object or class becomes reachable in the stub being written.
"""
from __future__ import annotations

import builtins
import sys
import types
import typing
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stubpy._constants import (
    DECORATOR_MODULES,
    MODERN_HOMES,
    TARGET_MODULE_PREFIX,
    TYPING_BACKPORTS,
    TYPING_CANDIDATES,
)
from stubpy.analysis.exports import public_home
from stubpy.analysis.origins import origin_of, relative_module
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext

from ._reexported import through_reexports

MISSING: Any = object()
_TYPING_HOMES = ("typing", "typing_extensions", "collections.abc", "abc", "builtins")
_SUPPLIED_HOMES: dict[str, str] = {
    **dict.fromkeys(TYPING_CANDIDATES - MODERN_HOMES.keys(), "typing"), **MODERN_HOMES, **DECORATOR_MODULES,
    **dict.fromkeys(TYPING_BACKPORTS, "typing_extensions"), "ABC": "abc", "abstractmethod": "abc",
    **dict.fromkeys(("Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"), "enum"),
    **dict.fromkeys(("dataclass", "InitVar", "KW_ONLY"), "dataclasses"), "partial": "functools",
}
_STUB_DEFINED = frozenset({"ClassSymbol", "FunctionSymbol", "OverloadGroup"})
_STANDARD_HOMES = frozenset({"typing", "typing_extensions", "collections", "abc", "dataclasses", "enum"})
_HOME_MODULES = frozenset(_SUPPLIED_HOMES.values()) | {"typing_extensions", "_collections_abc"}
TYPEVARS: tuple[type, ...] = tuple(t for t in (getattr(typing, n, None) for n in ("TypeVar", "ParamSpec", "TypeVarTuple"))
                                   if isinstance(t, type))


@dataclass(frozen=True)
class Binding:
    """How one name is reachable in a stub: the spelling written and the import it needs (``None`` for none).

    Examples
    --------
    >>> Binding("types.MappingProxyType", "import types").root
    'types'
    """

    name: str
    statement: str | None = None

    @property
    def root(self) -> str:
        """The name the statement binds (the first part of a dotted spelling)."""
        return self.name.split(".")[0]


class Binder:
    """The reachability rules of one stub (*ctx*); bindings are recorded only through :meth:`record`.

    Parameters
    ----------
    ctx : StubContext or None
        The stub being written; ``None`` binds class objects by their bare qualified name.

    Examples
    --------
    >>> Binder(None).bind_object(int)
    Binding(name='int', statement=None)
    """

    def __init__(self, ctx: StubContext | None) -> None:
        self.ctx = ctx

    def record(self, binding: Binding | None, *, overwrite: bool = True) -> str | None:
        """Add *binding*'s import to the stub and return its spelling; ``None`` passes through.

        With ``overwrite=False`` an import already recorded for the same root is kept.
        """
        if binding is None:
            return None
        if binding.statement is not None:
            self._keep(binding.root, binding, overwrite)
        return binding.name

    def record_import(self, root: str, statement: str, *, overwrite: bool = True) -> None:
        """Record *statement* as the import binding *root* (a fixed statement such as ``from typing import Any``)."""
        self._keep(root, Binding(root, statement), overwrite)

    def record_written(self, names: Iterable[str]) -> None:
        """Record the import each root name in *names*, written into the stub, needs: the source's own import of
        it (that wins), else the home stubpy supplies it from (``from collections.abc import Callable``)."""
        if self.ctx is None:
            return
        for name in names:
            stmt = self._written(name)
            if stmt is not None:
                self.record_import(name, stmt, overwrite=stmt == self._source_statement(name))

    def _written(self, name: str) -> str | None:
        """The statement binding *name* in the stub: the source's own import, else stubpy's supplied home."""
        ctx = self.ctx
        assert ctx is not None
        table = ctx.symbol_table
        if table is not None and type(table.get(name)).__name__ in _STUB_DEFINED:
            return None  # the stub defines it (an import of the same name would be a redefinition)
        stmt = self._source_statement(name)
        if stmt is not None:
            return stmt
        if name in _SUPPLIED_HOMES and not _defined_here(name, ctx):
            return f"from {_SUPPLIED_HOMES[name]} import {name}"
        return None

    def _source_statement(self, name: str) -> str | None:
        """The source's own import of *name*, past re-exporting modules; ``None`` for a star import, or for a
        ``typing`` / standard-library import of a name stubpy supplies from its modern home."""
        ctx = self.ctx
        assert ctx is not None
        stmt = ctx.import_map.get(name)
        if stmt is None or stmt.endswith("*"):
            return None
        parts = stmt.split()
        if name in _SUPPLIED_HOMES and parts[0] == "from" and parts[1].split(".")[0] in _STANDARD_HOMES:
            return None
        return through_reexports(stmt, ctx)

    def record_imports(self, imports: dict[str, str]) -> None:
        """Record already-resolved *imports* (root to statement), such as a staged result's, overwriting."""
        for root, statement in imports.items():
            self.record_import(root, statement)

    def _keep(self, root: str, binding: Binding, overwrite: bool) -> None:
        ctx = self.ctx
        if ctx is not None and not overwrite and binding.statement is not None:
            source = self._source_statement(root)
            if source is not None:  # the source's own binding beats a fallback
                binding = Binding(binding.name, source)
        if ctx is not None and binding.statement is not None and (overwrite or root not in ctx.extra_imports):
            ctx.extra_imports[root] = binding.statement
            ctx.bindings[root] = binding

    def bind(self, name: str, obj: Any = MISSING, origin: dict[str, Any] | SourceModule | None = None, *,
             listed: bool = False) -> Binding | None:
        """Bind *name*, written where *origin* (a runtime namespace or a harvested module) binds it to *obj*.

        Parameters
        ----------
        name : str
            A root name of annotation or default text.
        obj : object, optional
            What *name* is bound to where the text was written (runtime origins).
        origin : dict or SourceModule, optional
            The namespace the text was written in, or the harvested module (no-import mode).
        listed : bool
            For a harvested origin, its own names bind only when its ``__all__`` lists them.

        Returns
        -------
        Binding or None
            ``None`` when *name* cannot be made reachable.
        """
        if isinstance(origin, SourceModule):
            return self._bind_static(name, origin, listed)
        return self._bind_runtime(name, obj, origin if origin is not None else {})

    def bind_object(self, obj: Any) -> Binding | None:
        """Bind class *obj* by its qualified name: builtins, this module's classes, the source's import, or an
        import from its public home; module-qualified when this module defines a different class of that name."""
        ctx = self.ctx
        qualname = _true_qualname(obj)
        module = public_home(getattr(obj, "__module__", None), qualname, obj)
        if ctx is None:
            name = qualname if isinstance(qualname, str) and "<" not in qualname else getattr(obj, "__name__", None)
            return Binding(name) if name is not None else None
        if not isinstance(qualname, str) or not isinstance(module, str) or "<" in qualname:
            return None
        if module == "builtins":
            return self.bind_builtin(obj)
        head = qualname.split(".")[0]
        if module == ctx.module_name or ctx.module_namespace.get(head) is obj and _defined_in_source(head, ctx):
            return Binding(qualname)
        if head.startswith("_") and not _private_kept(module, head, ctx):
            return None
        if _shadowed(head, obj, ctx) and all(part.isidentifier() for part in module.split(".")):
            return self._module_qualified(module, qualname)
        stmt = ctx.import_map.get(head)
        if stmt is not None and not stmt.endswith("*"):
            bound = ctx.module_namespace.get(head) if ctx.module_namespace else None
            if isinstance(bound, types.ModuleType) and bound is not obj and getattr(bound, "__name__", None) == module:
                return Binding(f"{head}.{qualname}", stmt)
            return Binding(qualname, stmt)
        if module.startswith(TARGET_MODULE_PREFIX) or module == "__main__" or not all(
            part.isidentifier() for part in module.split(".")
        ):
            return None
        source = relative_module(module, ctx.module_name, "__path__" in ctx.module_namespace)
        return Binding(qualname, f"from {source} import {head}")

    def bind_builtin(self, obj: Any) -> Binding | None:
        """Bind a type defined in C: its builtin name, or ``types.X`` (``types.ModuleType`` reports
        ``builtins.module``, which is not a name in scope)."""
        name = getattr(obj, "__name__", None)
        if isinstance(name, str) and getattr(builtins, name, None) is obj:
            return Binding(name)
        exported = next((n for n, v in list(vars(types).items()) if v is obj and not n.startswith("_")), None)
        if exported is None:
            return None
        return Binding(f"types.{exported}", "import types" if self.ctx is not None else None)

    def _bind_runtime(self, name: str, obj: Any, owner_ns: dict[str, Any]) -> Binding | None:
        ctx = self.ctx
        assert ctx is not None
        if getattr(builtins, name, MISSING) is obj:
            return Binding(name)
        if (name in TYPING_CANDIDATES or name in TYPING_BACKPORTS) and getattr(obj, "__module__", "") in _TYPING_HOMES:
            return Binding(name, self._written(name))
        here = ctx.module_namespace.get(name, MISSING)
        if here is not MISSING and here is not obj:
            return self._shadowed_runtime(name, obj, owner_ns)
        if owner_ns is ctx.module_namespace or here is obj:
            stmt = ctx.import_map.get(name)
            if stmt is None and here is MISSING:
                return None
            return Binding(name, stmt if stmt is not None and not stmt.endswith("*") else None)
        if isinstance(obj, type) and not aliases_typing_form(name, obj):
            found = self.bind_object(obj)
            return found if found is not None and found.name == name else None
        module_name = owner_ns.get("__name__")
        star = self._star_bound(name, module_name)
        if star is not None:
            return star
        origin = origin_of(module_name, name) if isinstance(module_name, str) else None
        if origin is None or not _exported(*origin, ctx):
            return None
        target, there = origin
        source = relative_module(target, ctx.module_name, "__path__" in ctx.module_namespace)
        return Binding(name, f"from {source} import {there}" + (f" as {name}" if there != name else ""))

    def _star_bound(self, name: str, module_name: Any) -> Binding | None:
        """Bind *name*, which module *module_name* of the run binds only by a star import, by name from its home."""
        from ._static_names import _local_names, _star_statement

        ctx = self.ctx
        assert ctx is not None
        there = _harvested(sys.modules.get(module_name), ctx) if isinstance(module_name, str) else None
        if there is None or name in _local_names(there):
            return None
        stmt = _star_statement(name, there, ctx, {there.name})
        return Binding(name, stmt) if stmt is not None else None

    def _shadowed_runtime(self, name: str, obj: Any, owner_ns: dict[str, Any]) -> Binding | None:
        """Bind *name*, which this module defines as something else, module-qualified (``_errors.Seconds``)."""
        ctx = self.ctx
        assert ctx is not None
        if owner_ns is ctx.module_namespace:
            return None
        if isinstance(obj, type) and not aliases_typing_form(name, obj):
            found = self.bind_object(obj)
            return found if found is not None and found.name != name else None
        module_name = owner_ns.get("__name__")
        origin = origin_of(module_name, name) if isinstance(module_name, str) else None
        if origin is None or not _exported(*origin, ctx) or not all(p.isidentifier() for p in origin[0].split(".")):
            return None
        return self._module_qualified(*origin)

    def _bind_static(self, name: str, there: SourceModule, listed: bool) -> Binding | None:
        from ._static_names import _home, _local_names, _statement

        ctx = self.ctx
        assert ctx is not None
        if not _rebound(name, there):
            if hasattr(builtins, name):
                return Binding(name)
            if name in TYPING_CANDIDATES or name in TYPING_BACKPORTS:
                return Binding(name, self._written(name))
        here = ctx.source_module
        if name in _local_names(here):
            home = _home(name, there)
            if there.name == here.name or home is None or home == _home(name, here) or not all(
                part.isidentifier() for part in home.split(".")
            ):
                return Binding(name, ctx.import_map.get(name))
            return self._module_qualified(home, name, here)  # shadowed here: ``_errors.TimeoutError``
        stmt = _statement(name, there, ctx, listed=listed)
        return Binding(name, stmt) if stmt is not None else None

    def _module_qualified(self, module: str, qualname: str, here: SourceModule | None = None) -> Binding:
        """Import *module* itself and spell ``module_tail.Qualname`` (``from .. import _ext`` then ``_ext.Cls``),
        also when that module is the current module's own package; *here* is the harvested current module."""
        ctx = self.ctx
        assert ctx is not None
        parent, _, tail = module.rpartition(".")
        if parent:
            current, package = (here.name, here.is_package) if here is not None else (
                ctx.module_name, "__path__" in ctx.module_namespace)
            source = relative_module(parent, current, package)
            return Binding(f"{tail}.{qualname}", f"from {source} import {tail}")
        return Binding(f"{tail}.{qualname}", f"import {tail}")


def aliases_typing_form(name: str, obj: Any) -> bool:
    """Return ``True`` for a module name bound to a ``typing`` form under another name, such as ``Value = Any``."""
    return (getattr(obj, "__module__", "") in ("typing", "typing_extensions") and "." not in name
            and name not in TYPING_CANDIDATES and name not in TYPING_BACKPORTS and not isinstance(obj, TYPEVARS))


def _defined_here(name: str, ctx: StubContext) -> bool:
    """True when the module binds *name* to something other than the object stubpy supplies under it."""
    here = ctx.module_namespace.get(name, MISSING) if ctx.module_namespace else MISSING
    if here is not MISSING:
        supplied = getattr(sys.modules.get(_SUPPLIED_HOMES[name]), name, MISSING)
        return here is not supplied and getattr(here, "__module__", None) not in _HOME_MODULES
    sym = ctx.source_module.symbols if ctx.source_module is not None else None
    return sym is not None and any(name in {d.name for d in group}
                                   for group in (sym.classes, sym.functions, sym.variables, sym.typevar_decls))


def _rebound(name: str, module: SourceModule) -> bool:
    """True when *module*'s source binds *name* to its own definition or an import from a non-standard module, so
    a builtin or ``typing`` name of that spelling is not what it means (``from .errors import TimeoutError``)."""
    from ._static_names import _local_names

    sym = module.symbols
    imp = next((i for i in reversed(sym.imports) if i.local == name and i.name != "*"), None)
    if imp is not None:
        return imp.module is None or (imp.module.split(".")[0] not in _STANDARD_HOMES | {"builtins"})
    return name in _local_names(module)


def _exported(module_name: str, name: str, ctx: StubContext) -> bool:
    """Return ``True`` when the stub of *module_name* will define *name*: public and in ``__all__`` if any, or
    a private name that stub keeps (see :func:`~._static_names.stub_defines`)."""
    module = sys.modules.get(module_name)
    if name.startswith("_"):
        from ._static_names import stub_defines

        there = _harvested(module, ctx)
        return there is not None and stub_defines(name, there, ctx)
    names = getattr(module, "__all__", None) if module is not None else None
    return not isinstance(names, (list, tuple)) or name in names


def _private_kept(module_name: str, name: str, ctx: StubContext) -> bool:
    """False when *module_name* is a module of the run whose stub drops private *name*."""
    there = _harvested(sys.modules.get(module_name), ctx)
    if there is None:
        return True
    from ._static_names import stub_defines

    return stub_defines(name, there, ctx)


def _harvested(module: types.ModuleType | None, ctx: StubContext) -> SourceModule | None:
    """The harvested source of *module*, when it is a module of the run (other modules have no stub)."""
    file = getattr(module, "__file__", None)
    index = ctx.source_index
    if index is None or not isinstance(file, str) or index.harvested(Path(file)) is None:
        return None
    return index.module_at(Path(file))


def _true_qualname(obj: Any) -> Any:
    """``__qualname__``, or ``__name__`` when a metaclass rewrote the former to something its module does not
    resolve (celery's ``StepType`` sets it to ``"celery.bootsteps.Step"``)."""
    qualname = getattr(obj, "__qualname__", None)
    name = getattr(obj, "__name__", None)
    module = sys.modules.get(getattr(obj, "__module__", None) or "")
    if not isinstance(qualname, str) or not isinstance(name, str) or module is None or "<" in qualname:
        return qualname
    found: Any = module
    for part in qualname.split("."):
        found = getattr(found, part, None)
    return name if found is not obj and getattr(module, name, None) is obj else qualname


def _defined_in_source(name: str, ctx: StubContext) -> bool:
    """True when the module's own source defines class *name* (its ``__module__`` may name a public package).

    A ``Name = module.Class`` alias counts: the stub writes it, so *name* is bound there.
    """
    table = ctx.symbol_table
    sym = table.get(name) if table is not None else None
    if sym is None and table is not None:
        hidden = table.get(name, hidden=True)
        sym = hidden if type(hidden).__name__ == "VariableSymbol" else None
    info = getattr(sym, "ast_info", None)
    if sym is None or info is None:
        return False
    if type(sym).__name__ == "ClassSymbol":
        return True
    if type(sym).__name__ != "VariableSymbol":
        return False
    module = ctx.source_module
    values = [v.value_repr for v in module.symbols.variables if v.name == name] if module is not None else []
    return any(_dotted_name(v) for v in [getattr(info, "value_repr", None), *values])


def _dotted_name(value: str | None) -> bool:
    return bool(value) and "." in value and all(part.isidentifier() for part in value.split("."))


def _shadowed(head: str, obj: Any, ctx: StubContext) -> bool:
    """True when the current module defines its own *head*, so the imported class cannot keep that name."""
    local = ctx.module_namespace.get(head)
    return local is not None and local is not obj and getattr(local, "__module__", None) == ctx.module_name
