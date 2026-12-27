"""
Names each module of a run must keep in its stub because a sibling module imports them.
"""
from __future__ import annotations

import importlib.util
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from stubpy.analysis import vfs
from stubpy.analysis.exports import harvest_file
from stubpy.analysis.harvest import ASTSymbols, FunctionInfo, ImportInfo
from stubpy.analysis.loading import is_extension_file, module_stem
from stubpy.resolve.static import SourceIndex, SourceModule, dotted_name

from .._parsed import parse_file
from .used_members import used_members

_DOTTED_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")


def requested_names(sources: Iterable[Path], index: SourceIndex, members: bool = False) -> dict[Path, set[str]]:
    """Map each module file of *sources* to the names the other modules import from it.

    A name counts as imported when an import names it or when it is reached as an attribute of an imported
    module (``mod._Base`` in a base class or an annotation), so every private name a sibling's stub writes stays
    defined. Each file is parsed and harvested once into *index*, which also keeps the map (``index.requested``)
    and what the pipeline needs from the parse (``index.parsed``) until the file is rendered. With *members*, the
    private class members other modules read are requested too, as ``Class:_member`` (see :func:`used_members`).
    """
    paths = [Path(s).resolve() for s in sources]
    wanted = set(paths)
    for path in paths:
        if index.harvested(path) is None:
            symbols, parsed = parse_file(path, members)
            index.record(path, symbols)
            if parsed is not None:
                index.parsed[path] = parsed
    extensions = {dotted_name(p.with_name(module_stem(p) + ".py")): p for p in paths if is_extension_file(p)}
    found: dict[Path, set[str]] = {}
    for path in paths:
        current = _hand_stub(path) if is_extension_file(path) else index.module_at(path)
        if current is None:
            continue
        listed = set(current.symbols.all_exports or ())
        imports = [*current.symbols.imports, *current.symbols.deleted_imports]
        reached = [(imp.module, imp.name, False) for imp in imports if imp.module is not None]
        reached += _attribute_imports(current.symbols, imports)
        for module, name, defined_only in reached:
            if name == "*" and not listed:
                continue
            there = index.import_path(current, module)
            symbols = index.harvested(there) if there in wanted and there != path else None
            if symbols is None:
                extension, member = _extension_of(_absolute(module, current) or "", extensions)
                if extension is not None and name != "*":  # its stub keeps the name, private or not
                    found.setdefault(extension, set()).add(f"{member}.{name}" if member else name)
                continue
            if defined_only and name not in _defined(symbols):
                continue
            if name != "*":
                found.setdefault(there, set()).add(name)
            elif names := listed & {v.name for v in symbols.variables}:
                found.setdefault(there, set()).update(names)  # re-exported by the star, listed in __all__
    _through_stars(found, wanted, index)
    _return_privates(found, index)
    if members:
        for there, keys in used_members(paths, index).items():
            found.setdefault(there, set()).update(keys)
    index.requested = found
    return found


def member_names(names: set[str], member: str) -> set[str]:
    """The names of *names*, requested of an extension, that its attribute submodule *member* keeps.

    Names requested of a submodule the extension builds are recorded as ``<member>.<name>``; *member* ``""`` is
    the extension itself, which also keeps the class members requested of a source module (``Outer.Inner:_x``).

    Examples
    --------
    >>> sorted(member_names({"Mode", "errors._Reason", "errors.inner._Depth"}, "errors"))
    ['_Reason']
    >>> sorted(member_names({"Mode", "errors._Reason", "Outer.Inner:_x"}, ""))
    ['Mode', 'Outer.Inner:_x']
    """
    if not member:
        return {n for n in names if "." not in n or ":" in n}
    prefix = f"{member}."
    return {n[len(prefix):] for n in names if n.startswith(prefix) and "." not in n[len(prefix):]}


def _extension_of(module: str, extensions: dict[str, Path]) -> tuple[Path | None, str]:
    """The extension file among *extensions* that the dotted *module* is, or holds as an attribute submodule,
    and that submodule's attribute path (``""`` for the extension itself)."""
    if module in extensions:
        return extensions[module], ""
    parts = module.split(".")
    for i in range(len(parts) - 1, 0, -1):
        found = extensions.get(".".join(parts[:i]))
        if found is not None:
            return found, ".".join(parts[i:])
    return None, ""


def _through_stars(found: dict[Path, set[str]], wanted: set[Path], index: SourceIndex) -> None:
    """Pass each name requested of a module that binds it only by a star import on to the sibling the star reads
    (``io/__init__.py``: ``from .io import *``, where ``io.py`` imports ``PartitionsFiltered``), transitively: a
    stub re-exports an imported name only when asked, and a star carries only what the stub exports."""
    pending = list(found.items())
    while pending:
        path, names = pending.pop()
        module, symbols = index.module_at(path), index.harvested(path)
        if module is None or symbols is None:
            continue
        missing = names - _bound(symbols)
        for imp in symbols.imports if missing else ():
            if imp.name != "*" or imp.module is None:
                continue
            there = index.import_path(module, imp.module)
            star = index.harvested(there) if there in wanted and there != path else None
            if star is None:
                continue
            listed = star.all_exports
            carried = {n for n in missing if (n in listed if listed is not None else not n.startswith("_"))}
            new = carried - found.get(there, set())
            if new:
                found.setdefault(there, set()).update(new)
                pending.append((there, new))


def _bound(symbols: ASTSymbols) -> set[str]:
    """The names *symbols*' module binds itself: definitions and non-star imports."""
    bound = {c.name for c in symbols.classes} | {f.name for f in symbols.functions}
    bound |= {v.name for v in [*symbols.variables, *symbols.typevar_decls]}
    return bound | {(imp.asname or imp.name).partition(".")[0] for imp in symbols.imports if imp.name != "*"}


def _hand_stub(path: Path) -> SourceModule | None:
    """The hand-written ``.pyi`` beside the extension at *path*, whose annotations its stub takes."""
    stub = path.with_name(module_stem(path) + ".pyi")
    symbols = harvest_file(stub) if vfs.is_file(stub) else None
    return SourceModule(stub, dotted_name(stub), symbols) if symbols is not None else None


_NAME_RE = re.compile(r"(?<![\w.])_\w+")


def _return_privates(found: dict[Path, set[str]], index: SourceIndex) -> None:
    """Request the private names a requested function's return annotation uses from its own module.

    A decorator applied in another module writes its return type there (``visit: _CompilerProtocol`` from
    ``compiles() -> Callable[[_CompilerProtocol], _CompilerProtocol]``), so the home stub must keep the name.
    """
    for there, names in found.items():
        symbols = index.harvested(there)
        if symbols is None:
            continue
        defined = _defined(symbols)
        for fn in symbols.functions:
            if fn.name in names and fn.raw_return_annotation:
                names.update(n for n in _NAME_RE.findall(fn.raw_return_annotation) if n in defined)


def _defined(symbols: ASTSymbols) -> set[str]:
    """The names *symbols*' module defines at its top: variables, type declarations, classes and functions."""
    return {s.name for s in [*symbols.variables, *symbols.typevar_decls, *symbols.classes, *symbols.functions]}


def _attribute_imports(symbols: ASTSymbols, imports: list[ImportInfo]) -> list[tuple[str, str, bool]]:
    """``(module, name, defined_only)`` of each ``alias.name`` that *symbols*' stub text reaches through an
    imported module ``alias``: a private name, or (*defined_only*) a public one the module may leave out of its
    ``__all__`` (``Traversible = Visitable``, pytest's ``timing.Instant``), requested only when that module defines
    it, so a submodule or a re-export reached the same way is not."""
    modules: dict[str, str] = {}
    for imp in imports:
        if imp.module is None:
            modules[imp.asname or imp.name] = imp.name
        elif imp.name != "*":
            modules[imp.local] = imp.module + imp.name if imp.module.endswith(".") else f"{imp.module}.{imp.name}"
    found = []
    for text in _stub_texts(symbols) if modules else ():
        for chain in _DOTTED_RE.findall(text):
            parts = chain.split(".")
            at = next((i for i, p in enumerate(parts) if i and p.startswith("_") and not p.endswith("__")), 0)
            if at and (module := modules.get(".".join(parts[:at]))) is not None:
                found.append((module, parts[at], False))
            elif not at and (module := modules.get(".".join(parts[:-1]))) is not None:
                found.append((module, parts[-1], True))
    return found


def _stub_texts(symbols: ASTSymbols) -> Iterator[str]:
    """The base classes, annotations, type declarations and dotted aliases of *symbols*: the text its stub writes
    names from."""
    yield from (t.source_str for t in symbols.typevar_decls)
    yield from (v.annotation_str for v in symbols.variables if v.annotation_str)
    # ``MemInfo = _nrt._MemInfo``: written as an alias of what it names
    yield from (v.value_repr for v in symbols.variables
                if not v.annotation_str and v.value_repr and _DOTTED_RE.fullmatch(v.value_repr))
    for fn in symbols.functions:
        yield from _function_texts(fn)
    pending = list(symbols.classes)
    while pending:
        cls = pending.pop()
        yield from cls.bases
        yield from (v.annotation_str for v in [*cls.attributes, *cls.instance_attributes] if v.annotation_str)
        for fn in cls.methods:
            yield from _function_texts(fn)
        pending.extend(cls.classes)


def _function_texts(fn: FunctionInfo) -> Iterator[str]:
    yield from fn.raw_arg_annotations.values()
    if fn.raw_return_annotation:
        yield fn.raw_return_annotation


def _absolute(module: str, current: SourceModule) -> str | None:
    try:
        return importlib.util.resolve_name(module, current.package) if module.startswith(".") else module
    except (ImportError, ValueError):
        return None
