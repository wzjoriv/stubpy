"""
The reachability engine: how one name, object or class becomes reachable in the stub being written.
"""
from __future__ import annotations

import builtins
import sys
import types
import typing
from collections.abc import Iterable
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stubpy._constants import (
    DECORATOR_MODULES,
    MODERN_HOMES,
    TYPING_BACKPORTS,
    TYPING_CANDIDATES,
)
from stubpy.analysis.exports import public_home
from stubpy.analysis.origins import origin_of, relative_module
from stubpy.resolve.static import SourceModule
from stubpy.state.context import StubContext

from ._reexported import through_reexports

MISSING: Any = object()
STAGE_LOG: ContextVar[tuple[StubContext, list[tuple[str, Binding, bool]]] | None] = ContextVar(
    "STAGE_LOG", default=None)
SHADOWED: ContextVar[tuple[StubContext, frozenset[str], frozenset[str]] | None] = ContextVar("SHADOWED", default=None)
OUTER_IMPORTS: ContextVar[tuple[tuple[StubContext, dict[str, str]], ...]] = ContextVar("OUTER_IMPORTS", default=())


def is_imported(name: str, ctx: StubContext) -> bool:
    """True when *ctx* records an import of *name*, staged or in the stub a staged block will be accepted into."""
    return name in ctx.extra_imports or any(c is ctx and name in imports for c, imports in OUTER_IMPORTS.get())
_BUILTIN_TYPES = frozenset(n for n, v in vars(builtins).items() if isinstance(v, type) and not n[:1].isupper()
                           and not n.startswith("_"))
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
        log = STAGE_LOG.get()
        if log is not None and log[0] is ctx:
            log[1].append((root, binding, overwrite))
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
        from ._rules import Known, walk

        return walk(self, Known(name, obj, origin if origin is not None else {}, listed))

    def bind_object(self, obj: Any) -> Binding | None:
        """Bind class *obj* by its qualified name: builtins, this module's classes, the source's import, or an
        import from its public home; module-qualified when this module defines a different class of that name."""
        ctx = self.ctx
        qualname = _true_qualname(obj)
        module = public_home(getattr(obj, "__module__", None), qualname, obj, ctx.module_name if ctx is not None else None)
        if ctx is None:
            name = qualname if isinstance(qualname, str) and "<" not in qualname else getattr(obj, "__name__", None)
            return Binding(name) if name is not None else None
        if not isinstance(qualname, str) or not isinstance(module, str) or "<" in qualname:
            return None
        from ._rules import Known, walk

        return walk(self, Known(qualname.split(".")[0], obj, qualname=qualname, home=module))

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

    def bind_shadowed(self, name: str) -> Binding | None:
        """Bind *name* where the module or the class being written shadows it: an import a class member shadows
        as ``_module.name``, a builtin type as ``builtins.name``; ``None`` when nothing shadows it here."""
        scope = SHADOWED.get()
        if scope is None or scope[0] is not self.ctx:
            return None
        ctx, module, members = scope
        if name in members and (found := _from_import(ctx.import_map.get(name) or ctx.extra_imports.get(name))):
            source, there = found
            alias = "_" + source.replace(".", "_")
            return Binding(f"{alias}.{there}", f"import {source} as {alias}")
        if name in _BUILTIN_TYPES and (name in members or name in module):
            return Binding(f"builtins.{name}", "import builtins")
        return None

    def _star_bound(self, name: str, module_name: Any) -> Binding | None:
        """Bind *name*, which module *module_name* of the run binds only by a star import, by name from its home."""
        from ._static_names import _local_names, _star_statement

        ctx = self.ctx
        assert ctx is not None
        there = harvested_source(sys.modules.get(module_name), ctx) if isinstance(module_name, str) else None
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


def _from_import(stmt: str | None) -> tuple[str, str] | None:
    """``(module, name)`` of an absolute ``from module import name`` statement, else ``None``."""
    head, _, tail = (stmt or "").partition(" import ")
    if not head.startswith("from ") or head.startswith("from .") or "\n" in tail:
        return None
    name = tail.split(" as ")[0].strip()
    return (head[5:].strip(), name) if name.isidentifier() else None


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


def _exported(module_name: str, name: str, ctx: StubContext) -> bool:
    """Return ``True`` when the stub of *module_name* will define *name*: public and in ``__all__`` if any, or
    a private name that stub keeps (see :func:`~._static_names.stub_defines`)."""
    module = sys.modules.get(module_name)
    if name.startswith("_"):
        from ._static_names import stub_defines

        there = harvested_source(module, ctx)
        return there is not None and stub_defines(name, there, ctx)
    names = getattr(module, "__all__", None) if module is not None else None
    return not isinstance(names, (list, tuple)) or name in names


def harvested_source(module: types.ModuleType | None, ctx: StubContext) -> SourceModule | None:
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
