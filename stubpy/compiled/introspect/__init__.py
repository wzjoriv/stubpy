"""
Build the :class:`~stubpy.extend.SymbolTable` of a live compiled module.
"""
from __future__ import annotations

import ast
import builtins
import functools
import inspect
import sys
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stubpy._constants import MODULE_DUNDER_TYPES
from stubpy.analysis.exports import harvest_file, public_home, runtime_all
from stubpy.analysis.harvest import TypeVarInfo, VariableInfo
from stubpy.analysis.origins import origin_of
from stubpy.analysis.symbols import (
    AliasSymbol,
    ClassSymbol,
    FunctionSymbol,
    OverloadGroup,
    SymbolTable,
    VariableSymbol,
)
from stubpy.state.diagnostics import DiagnosticCollector, Stage

from ..capi import capi_attribute_types, capi_signatures
from ..detect import is_compiled_callable
from ..pyx import pyx_attribute_types, pyx_signatures
from ..signatures import array_metadata as keep_array_metadata
from ..typemap import TypeMapper
from ._classes import VARIADIC_PARAMS, class_info, homeless_namedtuple
from ._functions import Scope, callable_infos, is_hint_ignored
from ._hand_stub import (
    sibling_aliases,
    sibling_annotations,
    sibling_bases,
    sibling_classes,
    sibling_ignores,
    sibling_imports,
    sibling_params,
    sibling_signatures,
    sibling_typevars,
    sibling_variables,
)
from ._values import clear_instances, value_type

__all__ = ["CompiledTable", "build_compiled_table"]


@dataclass
class CompiledTable:
    """The symbol table of a compiled module and the imports its annotations need.

    Attributes
    ----------
    table : SymbolTable
        The module's symbols; hidden ones are kept out of the stub.
    imports : dict of str to str
        The imports the annotation texts are written against, keyed by the bound name: the module's own
        imports, from which the stub takes only those its written lines use.
    all_names : list of str or None
        The module's ``__all__``, or ``None`` when it defines none.
    """
    table: SymbolTable
    imports: dict[str, str] = field(default_factory=dict)
    all_names: list[str] | None = None


def _defined_here(obj: Any, module_name: str) -> bool:
    """True unless *obj* says it comes from another module."""
    owner = getattr(obj, "__module__", None)
    return not isinstance(owner, str) or owner == module_name


_HEAPTYPE = 1 << 9


def _named_after_parent(obj: Any, module_name: str) -> bool:
    """True for a C type or function this extension creates under its parent package's name (numpy's ``dtype``).

    The parent is pure Python, so no stub but this module's can define the class; the parent only
    re-exports it. The same holds for any pure-Python home that imports the name back from this extension.
    """
    home = getattr(obj, "__module__", None)
    home_file = getattr(sys.modules.get(home), "__file__", None) if isinstance(home, str) else None
    if not isinstance(home_file, str) or not home_file.endswith(".py"):
        return False
    name = getattr(obj, "__name__", None)
    if isinstance(name, str) and _imports_back(home, home_file, name, module_name):
        return True  # polars.exceptions does `from polars._plr import ColumnNotFoundError`: only this module defines it
    if not module_name.startswith(home + "."):
        return False
    return not (isinstance(obj, type) and obj.__flags__ & _HEAPTYPE)


def _imports_back(home: str, home_file: str, name: str, module_name: str) -> bool:
    """True when the pure-Python module *home* imports *name* from the extension *module_name*."""
    symbols = harvest_file(Path(home_file))
    if symbols is None:
        return False
    package = home if home_file.endswith("__init__.py") else home.rpartition(".")[0]
    for imp in symbols.imports:
        if imp.name != name or imp.module is None:
            continue
        level = len(imp.module) - len(imp.module.lstrip("."))
        base = package.split(".")[: len(package.split(".")) - (level - 1)] if level else []
        rest = imp.module[level:]
        target = ".".join([*base, rest] if rest else base) if level else imp.module
        if target == module_name:
            return True
    return False


def _claimed_elsewhere(cls: type, module_name: str) -> bool:
    """True for a class this extension defines under another module's name (``set_module``: pandas' ``Period``
    claims ``pandas``): the claimed home only re-exports it, by an import chain that leads back here."""
    home, name = cls.__module__, cls.__name__
    module = sys.modules.get(home) if isinstance(home, str) else None
    if module is None or home == module_name or vars(module).get(name) is not cls:
        return False
    return origin_of(home, name) == (module_name, name)


def _bound_here(obj: Any, module_name: str) -> bool:
    """True for a method bound to an instance of this module's class (``beta = _rand.beta`` in numpy)."""
    owner = getattr(obj, "__self__", None)
    return inspect.isroutine(obj) and owner is not None and not isinstance(owner, types.ModuleType)         and type(owner).__module__ == module_name


def _add(table: SymbolTable, symbol: Any, visible: bool) -> None:
    if visible:
        table.add(symbol)
    else:
        table.add_hidden(symbol)


def _function_symbol(name: str, obj: Any, scope: Scope, lineno: int) -> Any:
    infos = callable_infos(name, obj, scope)
    if len(infos) == 1:
        infos[0].lineno = lineno
        return FunctionSymbol(name, lineno, ast_info=infos[0])
    variants = []
    for info in infos:
        info.lineno = lineno
        variants.append(FunctionSymbol(name, lineno, ast_info=info))
    return OverloadGroup(name, lineno, variants=variants)


def _unhomed(cls: type) -> bool:
    """True for a compiled class claiming ``builtins`` that is no builtin (PyO3 classes without a ``module=``), or
    a module that is not loaded (a C type named ``"pkg.Name"`` for a ``pkg`` the extension is not part of), or a
    ``namedtuple`` built in Cython (it claims ``_frozen_importlib``): it can only belong to the module that holds it."""
    if cls.__module__ == "builtins":
        return getattr(builtins, cls.__name__, None) is not cls
    return isinstance(cls.__module__, str) and (cls.__module__ not in sys.modules or homeless_namedtuple(cls))


def build_compiled_table(
    module: types.ModuleType,
    *,
    diagnostics: DiagnosticCollector | None = None,
    include_private: bool = False,
    include_docstrings: bool = False,
    respect_all: bool = True,
    array_metadata: bool = False,
    infer_defaults: bool = False,
) -> CompiledTable:
    """Introspect a compiled *module* into a symbol table.

    Parameters
    ----------
    module : module
        The imported extension module.
    diagnostics : DiagnosticCollector, optional
        Receives an INFO for every callable stubbed without a signature.
    include_private : bool, optional
        As the :class:`~stubpy.Config` field of the same name.
        Defaults to ``False``.
    include_docstrings : bool, optional
        As the :class:`~stubpy.Config` field of the same name.
        Defaults to ``False``.
    respect_all : bool, optional
        As the :class:`~stubpy.Config` field of the same name.
        Defaults to ``True``.
    array_metadata : bool, optional
        As the :class:`~stubpy.Config` field of the same name.
        Defaults to ``False``.
    infer_defaults : bool, optional
        Type untyped parameters from their text-signature defaults
        (``default_inference="all"``).  Defaults to ``False``.

    Returns
    -------
    CompiledTable
        The table (private names and names outside ``__all__`` are hidden),
        the imports the annotations need and the module's ``__all__``.

    Examples
    --------
    >>> import types
    >>> mod = types.ModuleType("mypkg_ext")
    >>> mod.LIMIT = 3
    >>> build_compiled_table(mod).table.all_names()
    ['LIMIT']
    """
    name = module.__name__
    namespace = vars(module)
    local_classes = {
        obj: key for key, obj in namespace.items()
        if isinstance(obj, type) and obj.__name__ == key
        and (_defined_here(obj, name) or _named_after_parent(obj, name) or _unhomed(obj)
             or _claimed_elsewhere(obj, name))
    }
    typevars = {k: v for k, v in sibling_typevars(module).items() if k not in namespace}
    hand_classes = {k: v for k, v in sibling_classes(module).items() if k not in namespace}
    mapper = TypeMapper(name, {*namespace, *typevars, *hand_classes}, sibling_imports(module), namespace, set(local_classes.values()))
    scope = Scope(name, mapper, diagnostics if diagnostics is not None else DiagnosticCollector(),
                  include_docstrings=include_docstrings, include_private=include_private, infer_defaults=infer_defaults,
                  hand={**capi_attribute_types(module), **pyx_attribute_types(module), **sibling_annotations(module)},
                  hand_bases=sibling_bases(module), hand_ignores=sibling_ignores(module), hand_params=sibling_params(module),
                  hand_signatures=sibling_signatures(module),
                  pyx={**capi_signatures(module), **pyx_signatures(module)})
    exported = runtime_all(module)
    aliases = sibling_aliases(module)
    declared = sibling_variables(module)
    table = SymbolTable()
    with keep_array_metadata(array_metadata):
        try:
            for lineno, (key, obj) in enumerate(namespace.items(), start=1):
                if key in MODULE_DUNDER_TYPES and isinstance(obj, str):
                    _add(table, VariableSymbol(key, lineno, annotation_str=MODULE_DUNDER_TYPES[key]), True)
                    continue
                if key.startswith("__") or isinstance(obj, types.ModuleType) or is_hint_ignored(obj):
                    continue
                visible = (include_private or not key.startswith("_")) and (
                    exported is None or not respect_all or key in exported)
                alias = _alias_text(obj, aliases.get(key))
                if alias is not None:
                    info = TypeVarInfo(name=key, lineno=lineno, kind="TypeAlias", source_str=alias)
                    _add(table, AliasSymbol(key, lineno, ast_info=info, live_obj=obj), visible)
                elif isinstance(obj, type):
                    if local_classes.get(obj, key) != key:  # BDay = BusinessDay
                        info = VariableInfo(name=key, lineno=lineno, value_repr=local_classes[obj])
                        _add(table, VariableSymbol(key, lineno, ast_info=info), visible)
                    elif obj in local_classes:
                        _add(table, ClassSymbol(key, lineno, ast_info=class_info(obj, scope, lineno)), visible)
                    elif _builtin_alias(key, obj, namespace):  # ArrowIOError = IOError, select.error = OSError
                        info = VariableInfo(name=key, lineno=lineno, value_repr=obj.__name__)
                        _add(table, VariableSymbol(key, lineno, ast_info=info), visible)
                elif key in declared and not isinstance(obj, _FUNCTION_TYPES) and (ann := scope.hand_type(key)):
                    _add(table, VariableSymbol(key, lineno, annotation_str=ann), visible)  # a ufunc the stub types
                elif is_compiled_callable(obj) or callable(obj) and _defined_here(obj, name) or _bound_here(obj, name):
                    if _defined_here(obj, name) or _bound_here(obj, name):
                        _add(table, _function_symbol(key, obj, scope, lineno), visible)
                    elif _named_after_parent(obj, name) and isinstance(obj, _FUNCTION_TYPES):
                        _add(table, _function_symbol(key, obj, scope, lineno), visible)
                    elif _named_after_parent(obj, name):  # numpy's ufuncs: callable objects, so values
                        ann = value_type(obj, mapper, local_classes)
                        _add(table, VariableSymbol(key, lineno, annotation_str=ann), visible)
                elif (stmt := _foreign_type_alias(key, obj, name)) is not None:
                    mapper.imports.setdefault(key, stmt)
                else:
                    ann = value_type(obj, mapper, local_classes)
                    _add(table, VariableSymbol(key, lineno, annotation_str=ann), visible)
            for key, info in hand_classes.items():  # declared only in the stub beside the module
                _add(table, ClassSymbol(key, 0, ast_info=info),
                     (include_private or not key.startswith("_")) and (exported is None or key in exported))
                for decorator in info.decorators:  # ``@type_check_only``: imported as the stub beside it does
                    mapper(decorator)
            for key, (kind, declaration) in typevars.items():  # declared only in the stub beside the module
                table.add(AliasSymbol(key, 0, ast_info=TypeVarInfo(name=key, lineno=0, kind=kind, source_str=declaration)))
                mapper(declaration)
            if scope.variadic_generic:
                info = TypeVarInfo(name=VARIADIC_PARAMS, lineno=0, kind="TypeVarTuple",
                                   source_str=f"TypeVarTuple({VARIADIC_PARAMS!r})")
                table.add(AliasSymbol(VARIADIC_PARAMS, 0, ast_info=info))
                for name_, stmt in (("Generic", "from typing import Generic"),
                                    ("TypeVarTuple", "from typing_extensions import TypeVarTuple"),
                                    ("Unpack", "from typing_extensions import Unpack")):
                    mapper.imports.setdefault(name_, stmt)
        finally:
            clear_instances()
    scope.diagnostics.info(Stage.SYMBOL_TABLE, name, f"Compiled module introspected: {len(table)} symbols")
    return CompiledTable(table, dict(mapper.imports), exported)


_FUNCTION_TYPES = (types.FunctionType, types.BuiltinFunctionType, types.MethodType, functools.partial)


def _builtin_alias(key: str, obj: type, namespace: dict[str, Any]) -> bool:
    """Whether *obj* is a builtin class bound under another name (``error = OSError``), which only an alias does.

    Examples
    --------
    >>> _builtin_alias("error", OSError, {}), _builtin_alias("OSError", OSError, {}), _builtin_alias("e", OSError, {"OSError": 1})
    (True, False, False)
    """
    name = obj.__name__
    return (name != key and getattr(builtins, name, None) is obj and obj.__module__ == "builtins"
            and namespace.get(name, obj) is obj)


def _foreign_type_alias(key: str, obj: Any, module_name: str) -> str | None:
    """``from home import Name`` for a ``type`` alias (``TypeAliasType``) defined elsewhere and bound under its name,
    from its public module (numpy's ``NDArray`` from ``numpy.typing``, not ``numpy._typing._array_like``).

    Examples
    --------
    >>> _foreign_type_alias("x", 3, "m") is None
    True
    """
    kind = type(obj)
    if kind.__name__ != "TypeAliasType" or kind.__module__ not in ("typing", "typing_extensions"):
        return None
    home = getattr(obj, "__module__", None)
    if getattr(obj, "__name__", None) != key or not isinstance(home, str) or home == module_name:
        return None
    return f"from {public_home(home, key, obj, module_name)} import {key}"


def _alias_text(obj: Any, written: str | None) -> str | None:
    """The right-hand side for a typing alias value (``Literal[...]``, ``int | None``); ``None`` for other values.

    The stub beside the module spells it best (*written*); otherwise the value's repr is used when it is
    a type expression.
    """
    if not (isinstance(obj, types.UnionType) or getattr(obj, "__origin__", None) is not None
            and type(obj).__module__ in ("typing", "typing_extensions", "types")):
        return None
    if written:
        return written
    text = repr(obj).replace("typing.", "")
    try:
        ast.parse(text, mode="eval")
    except SyntaxError:
        return None
    return text if "<" not in text else None
