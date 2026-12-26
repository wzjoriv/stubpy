"""
Package-wide index of harvested sources for one run, keyed by file and by dotted module name.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stubpy.analysis import vfs
from stubpy.analysis.exports import harvest_file, module_file
from stubpy.analysis.harvest import ASTSymbols, ast_harvest


def dotted_name(path: Path) -> str:
    """Return the import name of the source file *path*, walking up ``__init__.py`` folders."""
    parts = [] if path.name == "__init__.py" else [path.stem]
    folder = path.parent
    while vfs.is_file(folder / "__init__.py"):
        parts.insert(0, folder.name)
        folder = folder.parent
    return ".".join(parts) or path.stem


@dataclass(eq=False)
class SourceModule:
    """One harvested module: its file, dotted name and AST symbols."""
    path: Path
    name: str
    symbols: ASTSymbols

    @property
    def is_package(self) -> bool:
        """True for a package ``__init__.py``."""
        return self.path.name == "__init__.py"

    @property
    def package(self) -> str:
        """The package relative imports resolve against."""
        return self.name if self.is_package else self.name.rpartition(".")[0]


@dataclass
class SourceIndex:
    """Harvested modules shared by every stub of one run; nothing is imported.

    *resolver* caches the run's :class:`StaticResolver`; *parsed* holds, per file still to
    render, what the caller learned from parsing it, so the file is parsed once; *requested* maps each
    module file of the run to the names its sibling modules import from it; *descendants* holds, per package
    folder, the subclasses of each of its classes.
    """
    _by_path: dict[Path, SourceModule | None] = field(default_factory=dict)
    resolver: Any = None
    parsed: dict[Path, Any] = field(default_factory=dict)
    requested: dict[Path, set[str]] = field(default_factory=dict)
    homes: dict[tuple[Path, str, int], tuple[list[str], list[str]]] = field(default_factory=dict, repr=False)
    reexports: dict[tuple[Path, str, int], str] = field(default_factory=dict, repr=False)
    descendants: dict[Path, Any] = field(default_factory=dict, repr=False)
    _resolved: dict[Path, Path] = field(default_factory=dict, init=False, repr=False)
    _files: dict[tuple[Path, str], Path | None] = field(default_factory=dict, init=False, repr=False)
    _branched: dict[Path, frozenset[str]] = field(default_factory=dict, init=False, repr=False)

    def _resolve(self, path: Path) -> Path:
        """Return *path* resolved, memoised for the run."""
        path = Path(path)
        found = self._resolved.get(path)
        if found is None:
            found = self._resolved[path] = path.resolve()
        return found

    def harvested(self, path: Path) -> ASTSymbols | None:
        """Return the symbols already harvested for *path*, without harvesting it."""
        module = self._by_path.get(self._resolve(path))
        return module.symbols if module is not None else None

    def module_at(self, path: Path, symbols: ASTSymbols | None = None) -> SourceModule | None:
        """Return the :class:`SourceModule` of the file at *path*, harvesting it on first use."""
        path = self._resolve(path)
        if path not in self._by_path:
            symbols = symbols if symbols is not None else harvest_file(path)
            self._by_path[path] = SourceModule(path, dotted_name(path), symbols) if symbols is not None else None
        return self._by_path[path]

    def modules(self) -> list[SourceModule]:
        """Return every module harvested so far."""
        return [m for m in self._by_path.values() if m is not None]

    def record(self, path: Path, symbols: ASTSymbols | None) -> None:
        """Store *symbols* as the harvest of *path*; ``None`` marks a file that does not harvest."""
        path = self._resolve(path)
        self._by_path[path] = SourceModule(path, dotted_name(path), symbols) if symbols is not None else None

    def forget(self, path: Path) -> None:
        """Drop the harvest of *path*, so its next lookup harvests the file again."""
        self._by_path.pop(self._resolve(path), None)

    def branch_bound(self, module: SourceModule, name: str) -> bool:
        """Whether *module* binds *name* inside a ``sys.version_info`` / ``sys.platform`` branch.

        The run's harvest keeps only the branch this interpreter takes, so a name that is a plain import here
        (``from types import CapsuleType`` on 3.13) may be something else on another version.
        """
        found = self._branched.get(module.path)
        if found is None:
            found = self._branched[module.path] = _branch_names(module.path)
        return name in found

    def import_path(self, current: SourceModule, module: str) -> Path | None:
        """Return the resolved file *module* (leading dots allowed) names when imported from *current*."""
        key = (current.path.parent, module)
        if key not in self._files:
            file = module_file(current.path, module)
            self._files[key] = self._resolve(file) if file is not None else None
        return self._files[key]

    def import_from(self, current: SourceModule, module: str) -> SourceModule | None:
        """Return the module *module* (leading dots allowed) names when imported from *current*."""
        file = self.import_path(current, module)
        return self.module_at(file) if file is not None else None


def _branch_names(path: Path) -> frozenset[str]:
    """The names *path* binds inside version branches; empty for a file without one."""
    try:
        source = vfs.read_source(path)
    except (OSError, ValueError):
        return frozenset()
    if "sys.version_info" not in source and "sys.platform" not in source:
        return frozenset()
    try:
        symbols = ast_harvest(source, version_branches=True)
    except (SyntaxError, ValueError):
        return frozenset()
    groups = (symbols.imports, symbols.variables, symbols.functions, symbols.classes)
    return frozenset(getattr(item, "local", None) or item.name for group in groups for item in group if item.branch)
