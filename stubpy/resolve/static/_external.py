"""
The members a class from outside the package binds, read from its stub or source without importing it.
"""
from __future__ import annotations

import importlib.machinery
import sys
from functools import lru_cache
from pathlib import Path

from stubpy.analysis import vfs
from stubpy.analysis.exports import harvest_file, module_file
from stubpy.analysis.harvest.models import ASTSymbols, ClassInfo
from stubpy.analysis.loading import installed_file

_MAX_DEPTH = 8
_TYPESHED_HOMES: tuple[tuple[str, ...], ...] = (("mypy", "typeshed", "stdlib"), ("typeshed_client", "typeshed"),
                                                 ("jedi", "third_party", "typeshed", "stdlib"))


@lru_cache(maxsize=1)
def _typeshed_stdlib() -> Path | None:
    """A bundled copy of typeshed's ``stdlib`` folder (mypy's, typeshed_client's or jedi's), found on ``sys.path``."""
    for home in _TYPESHED_HOMES:
        for entry in sys.path:
            folder = Path(entry or ".").joinpath(*home)
            if vfs.is_file(folder / "builtins.pyi"):
                return folder
    return None


def _stdlib_file(parts: list[str]) -> Path | None:
    """The typeshed stub of the standard-library module ``".".join(parts)``, else its ``.py`` source."""
    stubs = _typeshed_stdlib()
    if stubs is not None:
        target = stubs.joinpath(*parts)
        for candidate in (target / "__init__.pyi", target.with_name(target.name + ".pyi")):
            if vfs.is_file(candidate):
                return candidate
    path: list[str] | None = None
    spec = None
    for i in range(len(parts)):
        try:
            spec = importlib.machinery.PathFinder.find_spec(".".join(parts[:i + 1]), path)
        except (ImportError, ValueError):
            return None
        if spec is None:
            return None
        path = list(spec.submodule_search_locations or [])
    origin = spec.origin if spec is not None else None
    return Path(origin) if origin and origin.endswith((".py", ".pyi")) else None


@lru_cache(maxsize=1024)
def _symbols(path: Path) -> ASTSymbols | None:
    return harvest_file(path)


@lru_cache(maxsize=4096)
def _file_of(current: Path | None, module: str) -> Path | None:
    """The file of *module* (relative dots allowed against *current*): stdlib stubs first, then installed files."""
    parts = module.lstrip(".").split(".")
    if not module.startswith(".") and (parts[0] in sys.stdlib_module_names or parts[0] == "builtins"):
        return _stdlib_file(parts)
    return module_file(current, module) if current is not None else installed_file(parts)


def _class_in(path: Path, name: str, depth: int) -> tuple[Path, ClassInfo] | None:
    """The class *name* the file at *path* defines or imports."""
    symbols = _symbols(path) if depth <= _MAX_DEPTH else None
    if symbols is None:
        return None
    info = next((c for c in reversed(symbols.classes) if c.name == name), None)
    if info is not None:
        return path, info
    for imp in reversed(symbols.imports):
        if imp.local == name and imp.module is not None and imp.name != "*":
            source = _file_of(path, imp.module)
            return _class_in(source, imp.name, depth + 1) if source is not None else None
    for imp in symbols.imports:
        source = _file_of(path, imp.module) if imp.name == "*" and imp.module else None
        found = _class_in(source, name, depth + 1) if source is not None else None
        if found is not None:
            return found
    return None


def _base_of(path: Path, text: str, depth: int) -> tuple[Path, ClassInfo] | None:
    """The class a base expression *text* in the file at *path* names."""
    name = text.split("[")[0].strip()
    head, _, rest = name.rpartition(".")
    if not head:
        return _class_in(path, name, depth)
    first = head.partition(".")[0]
    symbols = _symbols(path)
    for imp in reversed(symbols.imports if symbols is not None else []):
        if imp.local != first:
            continue
        if imp.module is None:
            target = imp.name if imp.asname else first
        else:
            target = imp.module + ("" if imp.module.endswith(".") else ".") + imp.name
        source = _file_of(path, target + head[len(first):])
        return _class_in(source, rest, depth + 1) if source is not None else None
    return None


def _members(path: Path, info: ClassInfo, depth: int, seen: frozenset[str]) -> set[str]:
    """The names *info* and its readable ancestors bind in their bodies."""
    key = f"{path}:{info.name}"
    if key in seen or depth > _MAX_DEPTH:
        return set()
    found = {a.name for a in info.attributes} | {m.name for m in info.methods} | {c.name for c in info.classes}
    for text in info.bases:
        if "=" in text or text.strip() == "object":
            continue
        base = _base_of(path, text, depth + 1)
        if base is not None:
            found |= _members(*base, depth + 1, seen | {key})
    return found


@lru_cache(maxsize=1024)
def external_members(origin: str) -> frozenset[str]:
    """The names the class at the dotted path *origin* and its ancestors bind, read without importing.

    The class is read from an installed stub (a ``<pkg>-stubs`` package or a ``.pyi`` beside the module),
    the installed source, or for the standard library a bundled copy of typeshed's stubs, else its source.

    Parameters
    ----------
    origin : str
        Dotted import path of the class, e.g. ``"string.Template"``.

    Returns
    -------
    frozenset of str
        The attribute, method and nested class names; empty when the class cannot be read.

    Examples
    --------
    >>> "delimiter" in external_members("string.Template")
    True
    >>> external_members("no_such_module.Klass")
    frozenset()
    """
    module, _, name = origin.rpartition(".")
    path = _file_of(None, module) if module else None
    found = _class_in(path, name, 0) if path is not None else None
    return frozenset(_members(*found, 0, frozenset())) if found is not None else frozenset()
