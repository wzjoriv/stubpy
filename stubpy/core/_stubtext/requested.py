"""
Names each module of a run must keep in its stub because a sibling module imports them.
"""
from __future__ import annotations

import importlib.util
from collections.abc import Iterable
from pathlib import Path

from stubpy.analysis.extension_files import is_extension_file, module_stem
from stubpy.resolve.static import SourceIndex, SourceModule, dotted_name

from .._parsed import parse_file


def requested_names(sources: Iterable[Path], index: SourceIndex) -> dict[Path, set[str]]:
    """Map each module file of *sources* to the names the other modules import from it.

    Each file is parsed and harvested once into *index*, which also keeps the map (``index.requested``) and what the
    pipeline needs from the parse (``index.parsed``) until the file is rendered.
    """
    paths = [Path(s).resolve() for s in sources]
    wanted = set(paths)
    for path in paths:
        if index.harvested(path) is None:
            symbols, parsed = parse_file(path)
            index.record(path, symbols)
            if parsed is not None:
                index.parsed[path] = parsed
    extensions = {dotted_name(p.with_name(module_stem(p) + ".py")): p for p in paths if is_extension_file(p)}
    found: dict[Path, set[str]] = {}
    for path in paths:
        current = index.module_at(path)
        if current is None:
            continue
        listed = set(current.symbols.all_exports or ())
        for imp in [*current.symbols.imports, *current.symbols.deleted_imports]:
            if imp.module is None or imp.name == "*" and not listed:
                continue
            there = index.import_path(current, imp.module)
            symbols = index.harvested(there) if there in wanted and there != path else None
            if symbols is None:
                extension = extensions.get(_absolute(imp.module, current) or "")
                if extension is not None and imp.name != "*":
                    found.setdefault(extension, set()).add(imp.name)  # its stub keeps the name, private or not
                continue
            if imp.name != "*":
                found.setdefault(there, set()).add(imp.name)
            elif names := listed & {v.name for v in symbols.variables}:
                found.setdefault(there, set()).update(names)  # re-exported by the star, listed in __all__
    index.requested = found
    return found


def _absolute(module: str, current: SourceModule) -> str | None:
    try:
        return importlib.util.resolve_name(module, current.package) if module.startswith(".") else module
    except (ImportError, ValueError):
        return None
