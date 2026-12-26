"""
Import statements as bound names: parse, deduplicate by priority, merge per module and render.
Plain ``import x`` lines come first, then one ``from m import ...`` line per module, and one more for the names
imported under a ``# type: ignore``, which keeps its comment.
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass, replace

from stubpy.core._constants import IMPORT_LINE_LIMIT, TYPING_SINCE


@dataclass(frozen=True)
class ImportEntry:
    """One bound name: ``from module import name as asname``, or ``import name as asname`` (*module* ``None``)."""
    module: str | None
    name: str
    asname: str | None = None
    type_ignore: str | None = None

    @property
    def bound(self) -> str:
        """The key used to deduplicate: the bound name, or the full dotted name of an unaliased ``import a.b``."""
        if self.asname:
            return self.asname
        return self.name


_TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore(?:\[[^\]]*\])?")


def parse_entries(stmt: str) -> list[ImportEntry]:
    """Return the entries of one import statement, each carrying the ``# type: ignore[...]`` of the statement's
    first line; ``[]`` when it is not one.

    Examples
    --------
    >>> parse_entries("from os import sep as sep  # type: ignore[attr-defined]")[0].type_ignore
    '# type: ignore[attr-defined]'
    """
    stmt = stmt.strip()
    try:
        tree = ast.parse(stmt)
    except SyntaxError:
        return []
    out: list[ImportEntry] = []
    for node in tree.body:
        found = _TYPE_IGNORE.search(stmt.splitlines()[node.lineno - 1])
        ignore = found.group(0) if found else None
        if isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            out.extend(ImportEntry(module, a.name, a.asname, ignore) for a in node.names)
        elif isinstance(node, ast.Import):
            out.extend(ImportEntry(None, a.name, a.asname, ignore) for a in node.names)
    return out


class ImportSet:
    """Imports keyed by bound name; the first entry added for a name wins, so add in priority order, except that
    an import without a ``# type: ignore`` replaces the same import with one."""

    def __init__(self) -> None:
        self._entries: dict[str, ImportEntry] = {}
        self._stars: list[str] = []

    def add(self, stmt: str) -> None:
        """Add every entry of *stmt* whose bound name is still free."""
        for entry in parse_entries(stmt):
            if entry.module == "__future__":
                continue
            if entry.name == "*":
                if entry.module not in self._stars:
                    self._stars.append(entry.module or "")
                continue
            held = self._entries.setdefault(entry.bound, entry)
            if held.type_ignore and held == replace(entry, type_ignore=held.type_ignore):
                self._entries[entry.bound] = entry  # the same name imported plainly needs no ignore

    def add_names(self, module: str, names: list[str] | set[str]) -> None:
        """Add ``from module import name`` for each of *names*."""
        for name in names:
            self._entries.setdefault(name, ImportEntry(module, name))

    def retarget(self, version: tuple[int, int]) -> None:
        """Import names ``typing`` gained after *version* from ``typing_extensions``, the others from ``typing``."""
        for key, e in list(self._entries.items()):
            since = TYPING_SINCE.get(e.name)
            if since is None or e.module not in ("typing", "typing_extensions", "warnings"):
                continue
            if e.module == "warnings" and e.name != "deprecated":
                continue
            home = "warnings" if e.name == "deprecated" else "typing"
            self._entries[key] = ImportEntry(home if since <= version else "typing_extensions", e.name, e.asname)

    def plain_modules(self) -> set[str]:
        """The modules unaliased ``import a.b`` lines import (``a.b``; ``a`` and ``a.b`` are then reachable)."""
        return {e.name for e in self._entries.values() if e.module is None and not e.asname}

    def bound(self) -> set[str]:
        """Return the names bound so far."""
        return {e.asname or e.name.split(".")[0] for e in self._entries.values()}

    def lines(self) -> list[str]:
        """Return the plain imports, then one sorted line per module in the module order above."""
        dotted = {e.name.split(".")[0] for e in self._entries.values() if e.module is None and "." in e.name
                  and not e.asname}  # ``import pkg.sub`` binds ``pkg`` too
        plain = sorted({_plain(e) for e in self._entries.values() if e.module is None
                        and (e.asname or "." in e.name or e.name not in dotted)}, key=_plain_key)
        grouped: dict[tuple[str, str], set[str]] = {}
        for e in self._entries.values():
            if e.module is not None:
                grouped.setdefault((e.module, e.type_ignore or ""), set()).add(
                    f"{e.name} as {e.asname}" if e.asname else e.name)
        for module in self._stars:
            grouped.setdefault((module, ""), set())
        lines = plain
        for module, ignore in sorted(grouped, key=lambda k: (_module_key(k[0]), k[1])):
            if not ignore and module in self._stars:
                lines.append(f"from {module} import *")
            if names := grouped[module, ignore]:
                lines.append(_from_line(module, sorted(names, key=_name_key), ignore))
        return lines


def _module_key(module: str) -> tuple[int, str]:
    """Order modules as the standard library, then other absolute modules, then relative ones."""
    if module.startswith("."):
        return 2, module
    return (0 if module.split(".")[0] in sys.stdlib_module_names else 1), module


def _plain_key(line: str) -> tuple[int, str, str]:
    return (*_module_key(line.split()[1]), line)  # the line breaks ties: "import numpy" before "import numpy as np"


def _plain(e: ImportEntry) -> str:
    line = f"import {e.name} as {e.asname}" if e.asname else f"import {e.name}"
    return f"{line}  {e.type_ignore}" if e.type_ignore else line


def _name_key(item: str) -> tuple[int, str]:
    """Order names as isort's order-by-type does: CONSTANTS, then Classes, then everything else."""
    name = item.split(" ")[0]
    if name.isupper() and len(name) > 1:
        return 0, item
    return (1 if name[:1].isupper() else 2), item


def _from_line(module: str, names: list[str], ignore: str = "") -> str:
    """Render ``from module import a, b``, wrapped in parentheses when longer than the line limit, with *ignore*
    on the first line, where type checkers honour it for every name.

    Examples
    --------
    >>> _from_line("os", ["sep"], "# type: ignore[attr-defined]")
    'from os import sep  # type: ignore[attr-defined]'
    """
    comment = f"  {ignore}" if ignore else ""
    line = f"from {module} import {', '.join(names)}"
    if len(line) <= IMPORT_LINE_LIMIT:
        return line + comment
    inner = "".join(f"    {n},\n" for n in names)
    return f"from {module} import ({comment}\n{inner})"
