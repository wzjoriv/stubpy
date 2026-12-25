"""
Build a :class:`SymbolTable` by merging runtime objects with AST metadata.
"""
from __future__ import annotations

import ast
import builtins
import inspect
import types as _builtin_types
from typing import Any

from stubpy._constants import (
    ENUM_BASE_NAMES,
    MODULE_DUNDER_TYPES,
    MODULE_HOOK_SIGNATURES,
    UNINFORMATIVE_VALUE_TYPES,
)
from stubpy._names import declarable
from stubpy.analysis._constants import HIDDEN_MODULE_DUNDERS
from stubpy.analysis.exports import (
    bound_elsewhere,
    made_here,
    rebound_imports,
    runtime_home,
    star_bound_names,
)
from stubpy.analysis.harvest.models import (
    ASTSymbols,
    ClassInfo,
    FromCall,
    FunctionInfo,
    TypeVarInfo,
    VariableInfo,
    on_taken_path,
)
from stubpy.analysis.hints import is_ignored
from stubpy.analysis.replaced import replaced_by_instance
from stubpy.analysis.typeexpr import constructed_generic
from stubpy.state.diagnostics import DiagnosticCollector, Stage

from .models import AliasSymbol, ClassSymbol, FunctionSymbol, OverloadGroup, VariableSymbol
from .table import SymbolTable


def build_symbol_table(
    module: _builtin_types.ModuleType | None,
    module_name: str,
    ast_symbols: ASTSymbols,
    all_exports: set[str] | None = None,
    include_private: bool = False,
    diagnostics: DiagnosticCollector | None = None,
) -> SymbolTable:
    """Build a :class:`SymbolTable` from AST metadata and, when available, the live module.

    Symbols are added in this order: type aliases / TypeVars, classes
    (sorted by source line), functions, overload groups, variables.
    Classes, aliases and variables that are private or outside ``__all__``
    are held back as hidden symbols; the emitter promotes the ones a stub
    refers to (a TypeVar, a private base class).  A name
    defined more than once (``if``/``else`` or ``try``/``except`` variants)
    keeps its first definition.  Module dunders such as ``__version__`` and
    ``__getattr__`` count as public.

    Parameters
    ----------
    module : types.ModuleType or None
        The loaded module, or ``None`` when the module was not imported (all ``live_*``
        fields are then ``None``).
    module_name : str
        Synthetic module name, used to tell local classes from imported ones.
    ast_symbols : ASTSymbols
        Output of :func:`~stubpy.analysis.harvest.ast_harvest`.
    all_exports : set of str, optional
        When given, public names outside this set are dropped. Defaults to None.
    include_private : bool, optional
        Keep names starting with ``_``. Defaults to False.
    diagnostics : DiagnosticCollector, optional
        Receives notes about variables whose type cannot be determined. Defaults to None.

    Returns
    -------
    SymbolTable
        The populated table.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> table = build_symbol_table(None, "mymod", ast_harvest("class A: ...\\ndef f(): ...\\nX = 1"))
    >>> table.all_names()
    ['A', 'f', 'X']
    """
    table = SymbolTable()
    ast_class_map: dict[str, ClassInfo] = {c.name: c for c in ast_symbols.classes if on_taken_path(c.branch)}
    class_names = {c.name for c in [*ast_symbols.classes, *ast_symbols.deleted_classes]}
    enum_names = {c.name for c in ast_symbols.classes if any(b.rpartition(".")[2] in ENUM_BASE_NAMES for b in c.bases)}

    overload_groups_ast: dict[tuple[str, tuple], list[FunctionInfo]] = {}
    for fn in ast_symbols.functions:
        if fn.is_overload:
            overload_groups_ast.setdefault((fn.name, fn.branch), []).append(fn)

    def _live_module(branch: tuple) -> _builtin_types.ModuleType | None:
        return module if on_taken_path(branch) else None

    def _include(name: str) -> bool:
        if name.startswith("__") and name.endswith("__"):
            return True
        if name.startswith("_"):
            return include_private
        if all_exports is not None and name not in all_exports:
            return False
        return True

    def _for_type_checkers(sym: Any) -> bool:
        """Declared in a module-level ``if TYPE_CHECKING:`` block (public names only)."""
        line = getattr(sym, "lineno", 0)
        return not sym.name.startswith("_") and any(a <= line <= b for a, b in ast_symbols.type_checking_lines)

    def _place(sym: Any, branch: tuple = ()) -> None:
        sym.branch, sym.dormant = branch, not on_taken_path(branch)
        if sym.name.startswith("__") and sym.name.endswith("__") and sym.name in HIDDEN_MODULE_DUNDERS:
            return
        if _include(sym.name) or _for_type_checkers(sym):
            table.add(sym)
        else:
            table.add_hidden(sym)

    defined: set[tuple[str, tuple]] = set()

    def _first(name: str, branch: tuple = ()) -> bool:
        if (name, branch) in defined:
            return False
        defined.add((name, branch))
        return True

    for tv in ast_symbols.typevar_decls:
        if not _first(tv.name, tv.branch):
            continue
        live_obj = _live(_live_module(tv.branch), tv.name)
        _place(AliasSymbol(name=tv.name, lineno=tv.lineno, ast_info=tv, live_obj=live_obj), tv.branch)

    for sym in _class_symbols(module, module_name, ast_symbols, ast_class_map, lambda name: True):
        if _first(sym.name, sym.branch):
            _place(sym, sym.branch)

    for ci in ast_symbols.deleted_classes:  # written only when a kept name refers to it
        if (ci.name, ci.branch) not in defined:
            live_type = _deleted_class(module, module_name, ci.name)
            table.add_hidden(ClassSymbol(name=ci.name, lineno=ci.lineno, live_type=live_type, ast_info=ci))

    overloaded = set(overload_groups_ast)
    for fi in ast_symbols.functions:
        if fi.is_overload or (fi.name, fi.branch) in overloaded or not _first(fi.name, fi.branch):
            continue
        live_func = _live_callable(_live_module(fi.branch), fi.name)
        if is_ignored(live_func, fi):
            continue
        if fi.decorators and replaced_by_instance(live_func):
            call = FromCall.of_decorator(fi.decorators[0])
            value = VariableInfo(name=fi.name, lineno=fi.lineno, branch=fi.branch, call=call)
            _place(_variable_symbol(_live_module(fi.branch), value, None, module_name, set(), class_names, enum_names),
                   fi.branch)
            continue
        _place(FunctionSymbol(name=fi.name, lineno=fi.lineno, live_func=live_func, ast_info=fi), fi.branch)

    for (name, branch), variants in overload_groups_ast.items():
        if not _first(name, branch):
            continue
        live_func = _live_callable(_live_module(branch), name)
        if is_ignored(live_func) or any(v.hint_ignore for v in variants):
            continue
        lineno = variants[0].lineno if variants else 0
        group = OverloadGroup(name=name, lineno=lineno, live_func=live_func)
        for variant_fi in variants:
            group.variants.append(FunctionSymbol(
                name=name,
                lineno=variant_fi.lineno,
                live_func=live_func,
                ast_info=variant_fi,
            ))
        _place(group, branch)

    imported = {imp.local for imp in ast_symbols.imports}
    variables_by_name: dict[tuple[str, tuple], list[VariableInfo]] = {}
    for vi in ast_symbols.variables:
        variables_by_name.setdefault((vi.name, vi.branch), []).append(vi)
    declared = {vi.name for vi in ast_symbols.variables if not vi.branch and vi.annotation_str} | {
        name for name, branch in defined if not branch}
    live_all = getattr(module, "__all__", None) if module is not None else None
    listed = set(all_exports or ()) | ({n for n in live_all if isinstance(n, str)}
                                       if isinstance(live_all, (list, tuple)) else set())
    for (name, branch), infos in variables_by_name.items():
        if (name, branch) in defined:
            continue
        if not branch and name in listed and _imported_class(module, name, infos, module_name):
            continue  # ``generic = allTypes["generic"]``: written as the import of the class (emit.reexports)
        if branch and name in declared and not any(vi.annotation_str for vi in infos):
            continue  # ``windll: Any = None`` or ``class Math_unary`` rebound under a branch: the declaration stands
        made = _made_function(_live_module(branch), name, module_name, infos)
        if made is not None:
            defined.add((name, branch))
            _place(FunctionSymbol(name=name, lineno=infos[0].lineno, live_func=made, ast_info=None), branch)
            continue
        sym = _variable_symbol(_live_module(branch), _merge_variable_infos(infos),
                               diagnostics if _include(name) else None, module_name, imported, class_names, enum_names)
        if name in imported and not sym.annotation_str and not sym.inferred_type_str:
            continue
        defined.add((name, branch))
        _place(sym, branch)

    runtime_only = listed or _unlisted_runtime_names(module, live_all, ast_symbols)
    if module is not None and runtime_only:  # names that exist only at run time (globals().update, C code)
        aliases: dict[str, type] = {}
        stale = rebound_imports(module, ast_symbols)  # numpy's ``from builtins import bool``, then ``numpy.bool``
        for name in sorted(runtime_only - {n for n, _ in defined} - (imported - stale)
                           - star_bound_names(module, ast_symbols)):
            if table.get(name, hidden=True) is not None:
                continue
            value = _live(module, name)
            if isinstance(value, type) and value.__module__ == module_name:
                if value.__name__ == name:
                    table.add(ClassSymbol(name=name, lineno=10**9, live_type=value, ast_info=None))  # numpy.dtypes (C)
                else:
                    aliases[name] = value
                continue
            if isinstance(value, type) and not bound_elsewhere(value, module_name, vars(module)):
                if value.__name__ == name:  # no other stub can define it (numpy's scalar types in numerictypes)
                    table.add(ClassSymbol(name=name, lineno=10**9, live_type=value, ast_info=None))
                else:
                    aliases[name] = value  # ``byte = int8``, once int8 is defined
                continue
            if isinstance(value, _builtin_types.FunctionType) and made_here(value, module_name):
                table.add(FunctionSymbol(name=name, lineno=10**9, live_func=value, ast_info=None))  # made here
                continue
            skipped = (type, _builtin_types.ModuleType)  # classes, functions: re-exported; modules: submodules
            if value is None or isinstance(value, skipped) or callable(value) or name.startswith("__"):
                continue  # classes and functions are re-exported from their home module (see emit.reexports)
            vi = VariableInfo(name=name, lineno=10**9)
            table.add(_variable_symbol(module, vi, diagnostics, module_name, imported, class_names, enum_names))
        for name, value in aliases.items():
            target = table.get(value.__name__, hidden=True)
            if isinstance(target, ClassSymbol) and target.live_type is value:
                decl = TypeVarInfo(name=name, lineno=10**9, kind="TypeAlias", source_str="")  # no source: its value
                table.add(AliasSymbol(name=name, lineno=10**9, ast_info=decl, live_obj=value))

    return table


def _unlisted_runtime_names(module: _builtin_types.ModuleType | None, live_all: Any, ast_symbols: ASTSymbols) -> set[str]:
    """The public names of a module without ``__all__`` that only its run time binds (``globals()["x"] = ...``), when
    a stub can declare them (pyarrow's ``globals()["and"] = and_`` cannot be). Classes are left out: one a factory
    builds (sqlalchemy's ``AnnotatedAlias``, from ``type(name, bases, ...)``) mixes bases the source never puts
    together, so its stub would report their conflicts; a listed one is still stubbed."""
    if module is None or live_all is not None:
        return set()
    known = ast_symbols.bound_names | {c.name for c in ast_symbols.classes} | {f.name for f in ast_symbols.functions} | {
        v.name for v in ast_symbols.variables} | {i.local for i in ast_symbols.imports} | {
        d.name for d in ast_symbols.typevar_decls}
    return {n for n, v in vars(module).items() if isinstance(n, str) and not n.startswith("_") and n not in known
            and declarable(n) and not isinstance(v, type)}


def _deleted_class(module: _builtin_types.ModuleType | None, module_name: str, name: str) -> type | None:
    """The class *name* a ``del`` removed from *module*, found through a value still bound there (its instance
    or a subclass)."""
    if module is None:
        return None
    for value in list(vars(module).values()):
        for kind in (value if isinstance(value, type) else type(value)).__mro__:
            if kind.__module__ == module_name and kind.__qualname__ == name:
                return kind
    return None


def _imported_class(module: _builtin_types.ModuleType | None, name: str, infos: list[VariableInfo],
                    module_name: str) -> bool:
    """True for an unannotated ``name = <expression>`` whose value is a class another module binds as *name*,
    so the stub imports it from there instead of writing an ``Incomplete`` variable a class body cannot inherit.
    A plain name or attribute value (``Alias = mod.Cls``) is left to the alias rules."""
    value = _live(module, name)
    if not isinstance(value, type) or value.__name__ != name or any(i.annotation_str for i in infos):
        return False
    if not all(i.value_repr and ("[" in i.value_repr or "(" in i.value_repr) for i in infos):
        return False
    return runtime_home(value, name, module_name, vars(module)) is not None


def _made_function(module: _builtin_types.ModuleType | None, name: str, module_name: str,
                   infos: list[VariableInfo]) -> Any | None:
    """The function a factory call made and the source binds under its own name, or ``None``.

    ``broyden2 = _nonlin_wrapper('broyden2', BroydenSecond)`` (scipy) builds a real function of this module
    with ``exec``; the stub needs a ``def`` for it, not a variable it cannot type.
    """
    value = _live(module, name)
    if any(i.annotation_str for i in infos):
        return None
    if isinstance(value, _builtin_types.MethodType) and isinstance(value.__func__, _builtin_types.FunctionType) \
            and isinstance(getattr(value.__func__, "__code__", None), _builtin_types.CodeType) \
            and not isinstance(value.__self__, (type, _builtin_types.ModuleType)):  # PyPy's built-ins lack Python code
        return value  # ``get = _REGISTRY.get``: a bound method of a module-level instance is a function here
    if not isinstance(value, _builtin_types.FunctionType):
        return None
    if value.__module__ != module_name or value.__name__ != name:
        return None
    return value if all(i.value_repr and "(" in i.value_repr for i in infos) else None


def _merge_variable_infos(infos: list[VariableInfo]) -> VariableInfo:
    """Return the first assignment of a variable, borrowing a type from a later one when it has none."""
    first = infos[0]
    if first.annotation_str or first.inferred_type_str:
        return first
    for later in infos[1:]:
        if later.annotation_str or later.inferred_type_str:
            return VariableInfo(
                name=first.name,
                lineno=first.lineno,
                annotation_str=later.annotation_str,
                value_repr=first.value_repr,
                inferred_type_str=later.inferred_type_str,
                branch=first.branch,
            )
    return first


def _live(module: _builtin_types.ModuleType | None, name: str) -> Any | None:
    """Return ``module.<name>`` from its namespace, without triggering a module ``__getattr__``."""
    if module is None:
        return None
    try:
        return vars(module).get(name)
    except TypeError:
        return None


def _live_callable(module: _builtin_types.ModuleType | None, name: str) -> Any | None:
    """Return ``module.<name>`` when it is callable, else ``None``."""
    candidate = _live(module, name)
    return candidate if callable(candidate) else None


def _class_symbols(
    module: _builtin_types.ModuleType | None,
    module_name: str,
    ast_symbols: ASTSymbols,
    ast_class_map: dict[str, ClassInfo],
    include: Any,
) -> list[ClassSymbol]:
    """Return the class symbols to emit, sorted by source line."""
    entries: list[tuple[int, ClassSymbol]] = []
    live_names: set[str] = set()
    assigned = {v.name for v in ast_symbols.variables} | {tv.name for tv in ast_symbols.typevar_decls}

    if module is not None:
        for obj in list(vars(module).values()):
            if not isinstance(obj, type) or getattr(obj, "__module__", None) != module_name:
                continue
            if not include(obj.__name__):
                continue
            ai = ast_class_map.get(obj.__name__)
            if is_ignored(obj, ai) or (ai is None and obj.__name__ not in assigned):
                continue
            if ai:
                lineno = ai.lineno
            else:
                try:
                    lineno = inspect.getsourcelines(obj)[1]
                except Exception:
                    lineno = 0
            sym = ClassSymbol(name=obj.__name__, lineno=lineno, live_type=obj, ast_info=ai)
            sym.branch = ai.branch if ai is not None else ()
            entries.append((lineno, sym))
            live_names.add(obj.__name__)
    for ci in ast_symbols.classes:
        live_here = module is not None and on_taken_path(ci.branch) and ci.name in live_names
        if live_here or not include(ci.name) or ci.hint_ignore:
            continue
        sym = ClassSymbol(name=ci.name, lineno=ci.lineno, live_type=None, ast_info=ci)
        sym.branch = ci.branch
        entries.append((ci.lineno, sym))

    return [sym for _, sym in sorted(entries, key=lambda t: t[0])]


def _live_type_name(value: Any, module: _builtin_types.ModuleType | None, module_name: str,
                    imported: set[str]) -> str | None:
    """Return a type name for *value* that is valid in the stub: a builtin, a local class or an imported one.

    An imported name counts only when it binds that class; a class reached through an imported module is
    written ``module.Class`` (PIL's ``from . import Image`` holds the class ``Image.Image``).
    """
    kind = type(value)
    name = kind.__name__
    if getattr(builtins, name, None) is kind:
        return None if name in UNINFORMATIVE_VALUE_TYPES else name
    if kind.__module__ == module_name and "<" not in kind.__qualname__:
        return kind.__qualname__
    if module is None:
        return None
    if name in imported and getattr(module, name, None) is kind:
        return name
    for alias in sorted(imported):
        bound = getattr(module, alias, None)
        if isinstance(bound, _builtin_types.ModuleType) and getattr(bound, name, None) is kind:
            return f"{alias}.{name}"
    return None


def _instance_of_local_class(value_repr: str | None, local_classes: set[str], local_enums: set[str]) -> str | None:
    """Return ``Cls`` for a right-hand side ``Cls(...)`` of a local class (``Cls[int]`` for ``Cls[int](...)``) or
    ``Cls.MEMBER`` of a local enum."""
    try:
        node = ast.parse(value_repr or "", mode="eval").body
    except SyntaxError:
        return None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in local_classes:
        return node.func.id
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript) and isinstance(node.func.value, ast.Name) \
            and node.func.value.id in local_classes:
        return constructed_generic(value_repr, node.func.value.id)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in local_enums:
        return node.value.id
    return None


def _variable_symbol(
    module: _builtin_types.ModuleType | None,
    vi: VariableInfo,
    diagnostics: DiagnosticCollector | None,
    module_name: str = "",
    imported: set[str] | None = None,
    local_classes: set[str] | None = None,
    local_enums: set[str] | None = None,
) -> VariableSymbol:
    """Build a :class:`VariableSymbol`, inferring a type when there is no annotation."""
    live_value = _live(module, vi.name)
    inferred: str | None = None
    if vi.annotation_str is None:
        if live_value is not None:
            inferred = _live_type_name(live_value, module, module_name, imported or set())
            inferred = constructed_generic(vi.value_repr, inferred or "") or inferred
        if inferred is None and vi.inferred_type_str and vi.inferred_type_str != "None":
            inferred = vi.inferred_type_str
        if inferred is None and live_value is None:
            inferred = _instance_of_local_class(vi.value_repr, local_classes or set(), local_enums or set())
        if inferred is None and vi.name in MODULE_DUNDER_TYPES:
            inferred = MODULE_DUNDER_TYPES[vi.name]
    if inferred is None and vi.annotation_str is None and diagnostics is not None and vi.name not in MODULE_HOOK_SIGNATURES:
        if live_value is not None:
            t = type(live_value).__name__
            if t in UNINFORMATIVE_VALUE_TYPES and not isinstance(live_value, _builtin_types.FunctionType):
                diagnostics.warning(
                    Stage.SYMBOL_TABLE,
                    vi.name,
                    f"Variable has uninformative runtime type {t!r}; "
                    "stub will omit the type annotation.",
                )
        elif vi.value_repr is not None:
            diagnostics.info(
                Stage.SYMBOL_TABLE,
                vi.name,
                f"Variable RHS {vi.value_repr!r} is not a literal; "
                "type cannot be inferred without importing the module.",
            )
    return VariableSymbol(
        name=vi.name,
        lineno=vi.lineno,
        live_value=live_value,
        annotation_str=vi.annotation_str,
        inferred_type_str=inferred,
        ast_info=vi,
    )

