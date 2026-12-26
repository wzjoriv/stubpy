"""
Run cache: a module whose source and package imports are unchanged since the last run reuses its stub.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from stubpy.config.options import Config
from stubpy.resolve.static import SourceIndex
from stubpy.state.diagnostics import Diagnostic, Level, Stage

from .._stubtext.requested import requested_names
from ..results import StubResult

CACHE_FILE = "stubs.json"


class RunCache:
    """Stub texts and diagnostics keyed by each module's source, its package imports and the run settings.

    Parameters
    ----------
    folder : pathlib.Path
        Where the cache file lives; created on :meth:`save`.
    config : Config
        The run options; a different config, stubpy or Python version starts from an empty cache.
    """

    def __init__(self, folder: Path, config: Config) -> None:
        from stubpy import __version__

        self.path = folder / CACHE_FILE
        self.salt = f"{__version__}|{sys.version}|{config!r}"
        self._members = config.keep_used_private and not config.include_private
        self.entries: dict[str, dict[str, object]] = {}
        self.hits = 0
        self._digests: dict[Path, str] = {}
        self._imports: dict[Path, set[str]] = {}
        self._scanned: dict[str, list] = {}  # path -> [digest, imported names], kept across runs
        self._requested: dict[str, dict[str, list[str]]] = {}  # group key -> {path: requested names}, last run
        self._requested_now: dict[str, dict[str, list[str]]] = {}
        self._homes_of: tuple[dict[str, Path], dict[Path, list[str]]] | None = None
        self._deps_of: dict[Path, set[Path]] = {}
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("salt") == self.salt and isinstance(data.get("stubs"), dict):
                self.entries = data["stubs"]
                self._scanned = data.get("imports") if isinstance(data.get("imports"), dict) else {}
                self._requested = data.get("requested") if isinstance(data.get("requested"), dict) else {}

    def requested(self, sources: list[Path], index: SourceIndex) -> dict[Path, set[str]]:
        """:func:`requested_names` of *sources*, reused while no file of them changed, so an unchanged run
        parses nothing."""
        paths = sorted(Path(s).resolve() for s in sources)
        h = hashlib.sha256(self.salt.encode())
        for path in paths:
            h.update(str(path).encode() + b"\0" + self._digest(path).encode())
        key = h.hexdigest()
        names = self._requested.get(key)
        if isinstance(names, dict):
            found = {Path(p): set(n) for p, n in names.items()}
            index.requested = found
        else:
            found = requested_names(paths, index, self._members)
        self._requested_now[key] = {str(p): sorted(n) for p, n in found.items()}
        return found

    def key(self, source: Path, modules: dict[str, Path]) -> str:
        """The digest of *source* and every module of *modules* it imports, directly or not."""
        homes = self._homes(modules)
        names = homes.get(source, [])
        seen: set[Path] = {source}
        queue = [source]
        while queue:
            path = queue.pop()
            for dep in self._deps(path, modules, homes):
                if dep not in seen:
                    seen.add(dep)
                    queue.append(dep)
        h = hashlib.sha256(self.salt.encode())
        for text, path in sorted((str(p), p) for p in seen):
            h.update(text.encode() + b"\0" + self._digest(path).encode())
        h.update(",".join(sorted(names)).encode())
        return h.hexdigest()

    def get(self, source: Path, key: str, output: Path | None) -> StubResult | None:
        """The cached result of *source* under *key*, or ``None``."""
        entry = self.entries.get(str(source))
        if not entry or entry.get("key") != key:
            return None
        self.hits += 1
        notes = tuple(Diagnostic(Level(d[0]), Stage(d[1]), d[2], d[3]) for d in entry["diagnostics"])  # type: ignore[union-attr]
        return StubResult(str(entry["text"]), notes, source, str(entry["module"]), output)

    def put(self, key: str, result: StubResult) -> None:
        """Remember *result* (an unmerged render) under *key*."""
        if result.source is None or not result.ok:
            return
        self.entries[str(result.source)] = {
            "key": key, "text": result.text, "module": result.module_name,
            "diagnostics": [[int(d.level), d.stage.value, d.symbol, d.message] for d in result.diagnostics],
        }

    def save(self) -> None:
        """Write the cache file atomically; a folder that cannot be written is left alone."""
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"salt": self.salt, "stubs": self.entries, "imports": self._scanned,
                           "requested": self._requested_now}, f)
            os.replace(tmp, self.path)

    def _digest(self, path: Path) -> str:
        if path not in self._digests:
            try:
                self._digests[path] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                self._digests[path] = ""
        return self._digests[path]

    def _homes(self, modules: dict[str, Path]) -> dict[Path, list[str]]:
        """*modules* inverted, path to its module names in order; built once per *modules* (one per run)."""
        if self._homes_of is None or self._homes_of[0] is not modules:
            homes: dict[Path, list[str]] = {}
            for name, path in modules.items():
                homes.setdefault(path, []).append(name)
            self._homes_of = (modules, homes)
            self._deps_of = {}
        return self._homes_of[1]

    def _deps(self, path: Path, modules: dict[str, Path], homes: dict[Path, list[str]]) -> set[Path]:
        """The module files the source at *path* imports, memoized for the run."""
        if path not in self._deps_of:
            package = (homes.get(path) or [""])[0]
            self._deps_of[path] = {modules[n] for n in self._local_imports(path, package, modules)}
        return self._deps_of[path]

    def _local_imports(self, path: Path, module: str, modules: dict[str, Path]) -> set[str]:
        """The names in *modules* that the source at *path* (module *module*) imports."""
        if path not in self._imports:
            digest, kept = self._digest(path), self._scanned.get(str(path))
            if isinstance(kept, list) and len(kept) == 2 and kept[0] == digest:
                self._imports[path] = set(kept[1])
            else:
                self._imports[path] = _imports(path, module, path.name == "__init__.py")
                self._scanned[str(path)] = [digest, sorted(self._imports[path])]
        found = set()
        for name in self._imports[path]:
            while name and name not in modules:
                name = name.rpartition(".")[0]
            if name:
                found.add(name)
        return found


def _imports(path: Path, module: str, is_package: bool) -> set[str]:
    """Every dotted name *path* imports, relative imports resolved, ``from m import x`` giving ``m`` and ``m.x``.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     src = pathlib.Path(folder) / "core.py"
    ...     _ = src.write_text("from . import util\\nimport os\\n")
    ...     sorted(_imports(src, "pkg.core", False))
    ['os', 'pkg', 'pkg.util']
    """
    try:
        tree = ast.parse(path.read_bytes())
    except (OSError, SyntaxError, ValueError):
        return set()
    base = module.split(".") if is_package else module.split(".")[:-1]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parent = base[: len(base) - node.level + 1] if node.level <= len(base) else []
                root = ".".join([*parent, *(node.module.split(".") if node.module else [])])
            else:
                root = node.module or ""
            if root:
                found.add(root)
                found.update(f"{root}.{a.name}" for a in node.names if a.name != "*")
    return found
