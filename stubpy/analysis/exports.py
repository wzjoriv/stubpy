"""
A module's export list: ``__all__`` with spliced entries, and the names a star import binds.
"""
from __future__ import annotations

import ast
import importlib.util
import itertools
import sys
import types as _builtin_types
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import vfs
from .harvest import ASTSymbols, ast_harvest
from .held_submodules import held_home
from .loading import installed_file
from .origins import origin_of

_MISSING: Any = object()


@lru_cache(maxsize=256)
def _harvest_source(path: str, source: str) -> ASTSymbols | None:
    try:
        return ast_harvest(source)
    except (SyntaxError, ValueError):
        return None


def harvest_file(path: Path) -> ASTSymbols | None:
    """Return the AST harvest of the file at *path*, cached per file content.

    Parameters
    ----------
    path : Path
        Source file to harvest; it may lie inside a zip archive.

    Returns
    -------
    ASTSymbols or None
        The harvested symbols, or ``None`` when the file is unreadable or has a syntax error.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as d:
    ...     file = pathlib.Path(d, "m.py")
    ...     _ = file.write_text("class A: ...\\n")
    ...     [c.name for c in harvest_file(file).classes]
    ['A']
    """
    try:
        return _harvest_source(str(path), vfs.read_source(path))
    except (OSError, SyntaxError, ValueError):
        return None


def module_file(current: Path, module: str) -> Path | None:
    """Return the source file of *module* (relative dots allowed) as imported from the file *current*.

    Absolute names resolve against the root of *current*'s package tree, then
    among installed packages (read, never imported).

    Parameters
    ----------
    current : Path
        The file doing the importing.
    module : str
        Module reference as written in the import, e.g. ``".sibling"`` or ``"pkg.mod"``.

    Returns
    -------
    Path or None
        The module's ``.py`` or ``__init__.py`` file, or ``None`` when not found.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as d:
    ...     root = pathlib.Path(d)
    ...     _ = (root / "a.py").write_text("")
    ...     _ = (root / "b.py").write_text("")
    ...     module_file(root / "a.py", ".b").name
    'b.py'
    """
    dots = len(module) - len(module.lstrip("."))
    parts = [p for p in module.lstrip(".").split(".") if p]
    if dots:
        base = current.parent
        for _ in range(dots - 1):
            base = base.parent
    else:
        base = current.parent
        while vfs.is_file(base / "__init__.py"):
            base = base.parent
    target = base.joinpath(*parts) if parts else base
    if vfs.is_file(target / "__init__.py"):
        return target / "__init__.py"
    file = target.with_suffix(".py")
    if parts and vfs.is_file(file):
        return file
    return installed_file(parts) if not dots else None


def static_all(path: Path, symbols: ASTSymbols | None = None, _depth: int = 0) -> list[str] | None:
    """Return ``__all__`` of the file at *path* from its source, following ``*other.__all__`` splices.

    A spliced name comes from ``from m import __all__ as name`` or is ``m.__all__`` of an imported module
    (``from . import m``); a change to ``__all__`` the source cannot be read for gives ``None``.

    Parameters
    ----------
    path : Path
        Source file to read.
    symbols : ASTSymbols, optional
        The file's harvest, to avoid harvesting it again. Defaults to None.

    Returns
    -------
    list of str or None
        The exported names, or ``None`` when ``__all__`` is missing or cannot be read statically.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as d:
    ...     file = pathlib.Path(d, "m.py")
    ...     _ = file.write_text("__all__ = ['a', 'b']\\n")
    ...     static_all(file)
    ['a', 'b']
    """
    symbols = symbols if symbols is not None else harvest_file(path)
    if symbols is None or symbols.all_exports is None or _depth > 16:
        return None
    if symbols.all_dynamic:
        return None
    names = list(symbols.all_exports)
    for spliced in symbols.all_spliced:
        ref = _spliced_module(spliced, symbols)
        target = module_file(path, ref) if ref else None
        extra = static_all(target, None, _depth + 1) if target is not None else None
        if extra is None:
            return None
        names.extend(extra)
    return names


def _spliced_module(spliced: str, symbols: ASTSymbols) -> str | None:
    """The module whose ``__all__`` *spliced* names: ``from m import __all__ as x`` or ``from . import m`` + ``m.__all__``."""
    if spliced.endswith(".__all__"):
        local = spliced[: -len(".__all__")]
        imp = next((i for i in symbols.imports if i.local == local and i.name != "__all__"), None)
        if imp is None:
            return None
        if imp.module is None:
            return imp.name
        return f"{imp.module}{imp.name}" if imp.module.endswith(".") else f"{imp.module}.{imp.name}"
    imp = next((i for i in symbols.imports if i.local == spliced and i.name == "__all__"), None)
    return imp.module if imp is not None else None


def runtime_all(module: _builtin_types.ModuleType | None) -> list[str] | None:
    """Return the live module's ``__all__`` when it is a list or tuple of strings, else ``None``.

    Parameters
    ----------
    module : types.ModuleType or None
        The imported module.

    Returns
    -------
    list of str or None
        A copy of ``__all__``, or ``None`` when it is absent, malformed or unreadable.

    Examples
    --------
    >>> import types
    >>> mod = types.ModuleType("mod")
    >>> mod.__all__ = ("a", "b")
    >>> runtime_all(mod)
    ['a', 'b']
    >>> runtime_all(types.ModuleType("empty")) is None
    True
    """
    try:
        names = getattr(module, "__all__", None) if module is not None else None
    except Exception:
        return None
    if isinstance(names, (list, tuple)) and all(isinstance(n, str) for n in names):
        return list(names)
    return None


def star_names(
    module_ref: str, path: Path, package: str | None, live: bool,
) -> list[str] | None:
    """Return the names ``from <module_ref> import *`` binds when the target declares ``__all__``.

    With *live*, the imported module's runtime ``__all__`` is used (the
    module is looked up in ``sys.modules`` relative to *package*);
    otherwise its source is read, and a name the source never binds (numpy's numerictypes fills ``globals()``)
    is left out unless the target star-imports in turn.

    Parameters
    ----------
    module_ref : str
        The module as written in the star import, relative dots included.
    path : Path
        The file containing the star import.
    package : str or None
        Package of the importing module, to resolve relative references.
    live : bool
        Prefer the runtime ``__all__`` of an already imported module.

    Returns
    -------
    list of str or None
        The bound names, or ``None`` when the target has no ``__all__``
        (a stub then keeps the star import).

    Examples
    --------
    >>> import json
    >>> star_names("json", Path("unused.py"), None, True)[:2]
    ['dump', 'dumps']
    """
    if live:
        try:
            name = importlib.util.resolve_name(module_ref, package or "") if module_ref.startswith(".") else module_ref
        except (ImportError, ValueError):
            name = None
        names = runtime_all(sys.modules.get(name)) if name else None
        if names is not None:
            return names
    target = module_file(path, module_ref)
    names = static_all(target) if target is not None else None
    symbols = harvest_file(target) if names is not None and target is not None else None
    if symbols is None or any(imp.name == "*" for imp in symbols.imports):
        return names
    bound = {d.name for d in [*symbols.classes, *symbols.functions, *symbols.variables, *symbols.typevar_decls]}
    bound |= {imp.local for imp in symbols.imports}
    return [n for n in names if n in bound]  # one ``__all__`` lists but only the run time binds is not there


def star_public_names(module_ref: str, package: str | None) -> list[str] | None:
    """The names ``from <module_ref> import *`` binds from an imported module without ``__all__``: its public
    attributes, sorted; ``None`` when the module is not imported.

    Examples
    --------
    >>> "loads" in star_public_names("pickle", None)
    True
    """
    try:
        name = importlib.util.resolve_name(module_ref, package or "") if module_ref.startswith(".") else module_ref
    except (ImportError, ValueError):
        return None
    module = sys.modules.get(name)
    if module is None:
        return None
    try:
        return sorted(n for n in list(vars(module)) if isinstance(n, str) and not n.startswith("_"))
    except Exception:
        return None


def static_public_names(current: Path, module_ref: str) -> list[str] | None:
    """The public top-level names the source of *module_ref* binds (defs, classes, assignments, imports), sorted;
    ``None`` when its file is not found or does not parse. What ``import *`` binds without ``__all__``."""
    target = module_file(current, module_ref)
    if target is None:
        return None
    try:
        tree = ast.parse(vfs.read_source(target))
    except (OSError, SyntaxError, ValueError):
        return None
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(t.id for t in targets if isinstance(t, ast.Name))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names if a.name != "*")
    return sorted(n for n in names if not n.startswith("_"))


def star_bound_names(module: _builtin_types.ModuleType, ast_symbols: ASTSymbols) -> set[str]:
    """The names the module's ``from m import *`` statements bind (``m``'s ``__all__``, else its public names)."""
    found: set[str] = set()
    for imp in ast_symbols.imports:
        if imp.name != "*" or not imp.module:
            continue
        try:
            name = importlib.util.resolve_name(imp.module, module.__package__ or "") if imp.module.startswith(".")                 else imp.module
        except (ImportError, ValueError):
            continue
        target = sys.modules.get(name)
        names = getattr(target, "__all__", None) if target is not None else None
        if isinstance(names, (list, tuple)):
            found.update(n for n in names if isinstance(n, str))
        elif target is not None:
            found.update(n for n in list(vars(target)) if isinstance(n, str) and not n.startswith("_"))
    return found


def rebound_imports(module: _builtin_types.ModuleType, ast_symbols: ASTSymbols) -> set[str]:
    """The names *module*'s top-level ``from m import name`` statements bind that the module rebinds at run time
    to something else: numpy's numerictypes imports ``bool`` from ``builtins``, then fills ``globals()`` with
    its scalar types, so its ``bool`` is ``numpy.bool``. Imports under ``if TYPE_CHECKING:`` are left out."""
    namespace = vars(module)
    found: set[str] = set()
    for imp in ast_symbols.imports:
        if imp.name == "*" or imp.module is None or imp.branch or imp.local not in namespace:
            continue
        if any(a <= imp.lineno <= b for a, b in ast_symbols.type_checking_lines):
            continue  # for type checkers only: the run time binds something else on purpose
        imported = _imported_object(imp, module)
        if imported is not _MISSING and imported is not namespace[imp.local]:
            found.add(imp.local)
    return found


def taken_imports(module: _builtin_types.ModuleType, ast_symbols: ASTSymbols) -> dict[str, str]:
    """``{name: statement}`` for each name several plain imports of *module* bind (psutil's ``from . import
    _pswindows as _psplatform`` under ``if WINDOWS:``, ``_pslinux`` under ``elif LINUX:``): the one whose
    object the module holds at run time, which a statement-order scan would not pick."""
    namespace = vars(module)
    by_name: dict[str, list[Any]] = {}
    for imp in ast_symbols.imports:
        if imp.name != "*" and not imp.branch and imp.local in namespace:
            by_name.setdefault(imp.local, []).append(imp)
    found: dict[str, str] = {}
    for name, imports in by_name.items():
        taken = [imp for imp in imports if _imported_object(imp, module) is namespace[name]]
        if len(imports) > 1 and len(taken) == 1:
            found[name] = _statement(taken[0])
    return found


def _imported_object(imp: Any, module: _builtin_types.ModuleType) -> Any:
    """The object import *imp* of *module* binds, when its source module is loaded; else ``_MISSING``."""
    package = module.__package__ or ""
    try:
        if imp.module is None:
            return sys.modules.get(imp.name, _MISSING) if imp.local != imp.name.partition(".")[0] else _MISSING
        source = sys.modules.get(importlib.util.resolve_name(imp.module, package) if imp.module.startswith(".")
                                 else imp.module)
    except (ImportError, ValueError):
        return _MISSING
    if source is None:
        return _MISSING
    found = getattr(source, imp.name, _MISSING)
    if found is _MISSING:  # ``from pkg import sub``: a submodule not yet bound as an attribute
        found = sys.modules.get(f"{source.__name__}.{imp.name}", _MISSING)
    return found


def _statement(imp: Any) -> str:
    alias = f" as {imp.local}" if imp.local != imp.name else ""
    return f"import {imp.name}{alias}" if imp.module is None else f"from {imp.module} import {imp.name}{alias}"


def public_home(module: Any, qualname: Any, obj: Any, here: str | None = None) -> Any:
    """*module*, or the nearest module without private parts that exposes *obj* under *qualname*.

    Tries the public ancestors of *module* first (``scipy.sparse.linalg._interface`` gives
    ``scipy.sparse.linalg``), then each private part without its underscore (numpy's
    ``numpy._typing._array_like.NDArray`` is ``numpy.typing.NDArray``), then a top-level ``_pyX`` as ``X``
    (``_pydatetime`` gives ``datetime``), then the public modules of the same package that re-export it when *module* is private
    (``pkg._internal._meta.Meta`` imported by ``pkg.meta`` gives ``pkg.meta``). *module* itself when no public
    module exposes *obj*. A public *module* gives way to its shortest ancestor package that binds *obj* as
    *qualname* and lists it in its ``__all__``, if any (``pkg.core.Group`` re-exported by ``pkg`` gives ``pkg``),
    unless that package contains *here*, the module being stubbed.

    Examples
    --------
    >>> import json
    >>> public_home("json._private_impl", "JSONDecoder", json.JSONDecoder)
    'json'
    """
    if not isinstance(module, str) or not isinstance(qualname, str):
        return module
    module = loaded_module(module, qualname, obj)
    parts = module.split(".")
    if not any(part.startswith("_") for part in parts) and "." not in qualname:
        return next((m for m in (".".join(parts[:i]) for i in range(1, len(parts)))
                     if _binds(sys.modules.get(m), qualname, obj) and not _within(here, m)), None) or _public_home(module, qualname, obj, parts)
    return _public_home(module, qualname, obj, parts)


def loaded_module(module: Any, qualname: Any, obj: Any) -> Any:
    """*module*, or the loaded module whose name ends with it and that holds *obj* as *qualname*.

    A C type's ``tp_name`` may leave out the package, so its ``__module__`` names nothing importable: numba's
    ``_nrt_python._MemInfo`` lives in ``numba.core.runtime._nrt_python``.
    """
    if not isinstance(module, str) or not isinstance(qualname, str) or module in sys.modules or obj is None:
        return module
    suffix = "." + module
    for name, loaded in list(sys.modules.items()):
        if not name.endswith(suffix):
            continue
        found: Any = loaded
        for part in qualname.split("."):
            found = getattr(found, part, None)
        if found is obj:
            return name
    held = held_home(module, qualname, obj)  # a class of a submodule an extension builds, named ``exceptions`` (pyo3)
    return held if held is not None else module


def _within(here: str | None, package: str) -> bool:
    return here is not None and (here == package or here.startswith(package + "."))


def _binds(module: Any, name: str, obj: Any) -> bool:
    """True when the loaded *module* holds *obj* as *name* in its namespace (no lazy ``__getattr__``) and its
    ``__all__``, if any, lists *name*."""
    try:
        if module is None or obj is None or vars(module).get(name) is not obj:
            return False
    except Exception:
        return False
    names = runtime_all(module)
    return names is None or name in names


def _public_home(module: str, qualname: str, obj: Any, parts: list[str]) -> str:
    as_written = [".".join(parts[:i]) for i in range(len(parts), 0, -1)]
    stripped = [".".join(p.lstrip("_") for p in parts[:i]) for i in range(len(parts), 0, -1)]
    pure = [module[3:]] if module.startswith("_py") and "." not in module else []
    for candidate in dict.fromkeys(as_written + stripped + pure):
        if not candidate or any(part.startswith("_") for part in candidate.split(".")):
            continue
        found: Any = sys.modules.get(candidate)
        for part in qualname.split("."):
            found = getattr(found, part, None)
        if found is obj and found is not None:
            return candidate
    if not any(part.startswith("_") for part in parts):
        return module
    return next(iter(_reexporters(module, qualname, obj)), module)


_INDEX: dict[str, dict[tuple[str, int], list[str]]] = {}
_SCANNED: dict[str, Any] = {}
_LOADED = [-1]


def _reexporters(module: str, name: str, obj: Any) -> list[str]:
    """The public modules of *module*'s package that bind class *obj* as *name*, nearest to *module* first.

    The index of each package's public names is built once and extended only when new modules are loaded.
    """
    if len(sys.modules) != _LOADED[0]:
        _LOADED[0] = len(sys.modules)
        for key, mod in list(sys.modules.items()):
            if _SCANNED.get(key) is mod or any(p.startswith("_") for p in key.split(".")):
                continue
            _SCANNED[key] = mod
            try:
                items = [(n, v) for n, v in vars(mod).items() if isinstance(n, str) and not n.startswith("_")]
            except Exception:
                continue
            index = _INDEX.setdefault(key.split(".")[0], {})
            for attr, value in items:
                if issubclass(type(value), type):  # not isinstance: a lazy proxy's __class__ may raise
                    index.setdefault((attr, id(value)), []).append(key)
    if not isinstance(obj, type) or "." in name:
        return []
    parts = module.split(".")
    found = [m for m in _INDEX.get(parts[0], {}).get((name, id(obj)), [])
             if getattr(sys.modules.get(m), name, None) is obj]
    shared = lambda m: len(list(itertools.takewhile(lambda p: p[0] == p[1], zip(m.split("."), parts, strict=False))))  # noqa: E731
    return sorted(found, key=lambda m: (-shared(m), len(m)))


def feeds_back(home: str, name: str, here: str) -> bool:
    """True when *home* gets *name* from module *here*: its imports lead here, or it is a package above *here*
    whose source does not define the name (a package re-exports its submodules)."""
    found = origin_of(home, name)
    if found is not None and found[0] == here:
        return True
    if not here.startswith(home + "."):
        return False
    file = getattr(sys.modules.get(home), "__file__", None)
    symbols = harvest_file(Path(file)) if isinstance(file, str) and file.endswith(".py") else None
    if symbols is None:
        return True
    return name not in {d.name for group in (symbols.classes, symbols.functions, symbols.variables) for d in group}


def acyclic_home(obj: Any, name: str, here: str) -> str | None:
    """A loaded module that defines *obj* as *name* (an extension module, or one whose source defines it) and does
    not get it from *here* (:func:`feeds_back`), fewest private parts first, then the shortest; ``None`` when there
    is none. For a public home whose stub chain leads back to *here*: numpy's numerictypes uses ``generic``,
    which ``numpy`` re-exports from ``_core``, whose ``numeric`` star-imports numerictypes; the class is written in
    ``numpy._core._multiarray_umath``, where the C type lives."""
    top = (getattr(obj, "__module__", None) or here).partition(".")[0]
    found = []
    for module_name, module in list(sys.modules.items()):
        if module_name == here or module_name.partition(".")[0] != top or module is None:
            continue
        try:
            if vars(module).get(name) is not obj:
                continue
        except TypeError:
            continue
        if not _defines(module, name) or feeds_back(module_name, name, here):
            continue
        parts = module_name.split(".")
        found.append((sum(p.startswith("_") for p in parts), len(parts), module_name))
    return min(found)[2] if found else None


def _defines(module: _builtin_types.ModuleType, name: str) -> bool:
    """True when *module* is an extension module, or its source defines *name* (not an import of it)."""
    file = getattr(module, "__file__", None)
    if not isinstance(file, str):
        return False
    if not file.endswith(".py"):
        return True
    symbols = harvest_file(Path(file))
    return symbols is not None and name in {d.name for group in (symbols.classes, symbols.functions,
                                                                  symbols.variables) for d in group}


def runtime_home(obj: Any, name: str, here: str, namespace: dict[str, Any] | None = None,
                 accept: Callable[[str, str], bool] | None = None) -> tuple[str, str] | None:
    """``(module, attribute)`` a stub of *here* can import *obj* (bound here as *name*) from, else ``None``.

    The candidates are the object's ``__module__`` and the modules *namespace* holds, under *name* or the object's
    own ``__name__`` (``ordered = OrderedDict``); one that gets the name from *here* is skipped (:func:`feeds_back`).
    When all of them do, a class is imported from the module that defines it (:func:`acyclic_home`).
    """
    own = getattr(obj, "__module__", None)
    homes = [own] if isinstance(own, str) else []
    homes += [m.__name__ for m in (namespace or {}).values() if isinstance(m, _builtin_types.ModuleType)]
    attrs = [a for a in dict.fromkeys([name, getattr(obj, "__name__", name)]) if isinstance(a, str)]
    found = next(((h, a) for h in dict.fromkeys(homes) for a in attrs
                  if h != here and getattr(sys.modules.get(h), a, None) is obj and not feeds_back(h, a, here)
                  and (accept is None or accept(h, a))), None)
    if found is None and isinstance(obj, type):  # every candidate leads back here: the module that defines it
        found = next(((h, a) for a in attrs if (h := acyclic_home(obj, a, here)) is not None
                      and (accept is None or accept(h, a))), None)
    return found


def made_here(function: Any, here: str) -> bool:
    """Whether no module but *here* can name *function*: it was defined in *here*, or it is a closure.

    >>> def outer():
    ...     def inner(): ...
    ...     return inner
    >>> made_here(outer(), "elsewhere"), made_here(len, "elsewhere")
    (True, False)
    """
    qualname = getattr(function, "__qualname__", "")
    return getattr(function, "__module__", None) == here or isinstance(qualname, str) and "<locals>" in qualname


def bound_elsewhere(cls: type, here: str, namespace: dict[str, Any] | None = None) -> bool:
    """True unless *here* is the only static source of class *cls*: no other module binds it without getting it
    from *here* (numpy's scalar types: ``numerictypes`` fills ``globals()`` with classes whose ``__module__`` is
    ``numpy``, which imports them back from it). A class whose ``__module__`` is not loaded counts as bound there."""
    home = getattr(cls, "__module__", None)
    if not isinstance(home, str) or home == here or home not in sys.modules:
        return True
    return runtime_home(cls, cls.__name__, here, namespace) is not None
