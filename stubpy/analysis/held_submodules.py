"""
Submodules a compiled extension builds with no file of their own (pybind11 ``def_submodule``, pyo3 submodules).
"""
from __future__ import annotations

import sys
import types
from collections.abc import Mapping
from typing import Any

from .loading import is_extension_file

_MAX_DEPTH = 8


def is_held_submodule(namespace: Mapping[str, Any], key: str) -> bool:
    """Report whether *key* in the module *namespace* is a submodule that module builds with no file of its own.

    pybind11's ``def_submodule`` names it ``<module>.<key>``; pyo3 and ``types.ModuleType`` give the bare *key*
    and leave it out of ``sys.modules``.  A submodule loaded from its own file is an ordinary module.

    Parameters
    ----------
    namespace : mapping
        The module's ``vars()``; its ``__name__`` and ``__file__`` are read.
    key : str
        The attribute name.

    Returns
    -------
    bool
        ``True`` for a submodule that is stubbed as part of the module.

    Examples
    --------
    >>> import types
    >>> ext = {"__name__": "pkg._ext", "errors": types.ModuleType("errors"), "fft": types.ModuleType("pkg._ext.fft"),
    ...        "sys": sys, "other": types.ModuleType("errors")}
    >>> [key for key in ext if is_held_submodule(ext, key)]
    ['errors', 'fft']
    """
    value = namespace.get(key)
    if not isinstance(value, types.ModuleType):
        return False
    name, file = getattr(value, "__name__", None), getattr(value, "__file__", None)
    if name == f"{namespace.get('__name__')}.{key}":
        return file is None or file == namespace.get("__file__")
    return (name == key and file is None and getattr(value, "__spec__", None) is None
            and sys.modules.get(key) is not value)


def held_home(name: str, qualname: str | None = None, obj: Any = None) -> str | None:
    """The import path of the bare-named submodule *name* that a loaded extension holds.

    pyo3 names ``pkg._rust.exceptions`` just ``exceptions``, which imports nothing; its classes claim that name.

    Parameters
    ----------
    name : str
        A module ``__name__`` that ``sys.modules`` does not know.
    qualname : str, optional
        With *obj*, only a submodule holding *obj* under this name counts (two extensions may each build an
        ``errors``).
    obj : object, optional
        The object looked up.

    Returns
    -------
    str or None
        ``<extension>.<attribute path>``; ``None`` when no loaded extension, or more than one, holds *name*.

    Examples
    --------
    >>> held_home("sys") is None, held_home("no_such_module_anywhere") is None
    (True, True)
    """
    if name in sys.modules:
        return None
    found: set[str] = set()

    def walk(module: types.ModuleType, path: str, depth: int) -> None:
        namespace = vars(module)
        for key, value in list(namespace.items()):
            if depth < _MAX_DEPTH and is_held_submodule(namespace, key):
                if value.__name__ == name and (qualname is None or _holds(value, qualname, obj)):
                    found.add(f"{path}.{key}")
                walk(value, f"{path}.{key}", depth + 1)

    for dotted, module in list(sys.modules.items()):
        if isinstance(module, types.ModuleType) and is_extension_file(getattr(module, "__file__", None) or ""):
            walk(module, dotted, 0)
    return found.pop() if len(found) == 1 else None


def _holds(module: types.ModuleType, qualname: str, obj: Any) -> bool:
    found: Any = module
    for part in qualname.split("."):
        found = getattr(found, part, None)
    return found is obj
