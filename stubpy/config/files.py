"""
Config file discovery (``stubpy.toml`` / ``[tool.stubpy]``) and loading.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from stubpy.config._constants import CONFIG_FILE_NAME, CONFIG_PATH_KEYS, PYPROJECT_FILE_NAME

from ._docstrings import DocstringTargets
from ._toml import parse_toml
from .options import Config


def find_config_file(start: str | os.PathLike[str] = ".") -> Path | None:
    """Return the nearest ``stubpy.toml`` or ``pyproject.toml`` with ``[tool.stubpy]`` at or above *start*.

    In each folder ``stubpy.toml`` wins over ``pyproject.toml``.  A file
    path starts the search in its folder.

    Parameters
    ----------
    start : str or os.PathLike, optional
        Folder (or file) to start the upward search from.  Defaults to ``"."``.

    Returns
    -------
    pathlib.Path or None
        The configuration file, or ``None`` when there is none.

    See Also
    --------
    load_config : Find and read the configuration in one step.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     _ = (pathlib.Path(folder) / "stubpy.toml").write_text("")
    ...     find_config_file(folder).name
    'stubpy.toml'
    """
    current = Path(start).resolve()
    if current.is_file():
        current = current.parent
    for folder in (current, *current.parents):
        stubpy_toml = folder / CONFIG_FILE_NAME
        if stubpy_toml.is_file():
            return stubpy_toml
        pyproject = folder / PYPROJECT_FILE_NAME
        if pyproject.is_file() and _stubpy_table(pyproject) is not None:
            return pyproject
    return None


def load_config(start: str | os.PathLike[str] = ".") -> Config:
    """Load the nearest stubpy configuration.

    Searches *start* and every folder above it for ``stubpy.toml`` (the whole
    file is the configuration; a file holding only a ``[tool.stubpy]`` table
    is read the same way) or a ``pyproject.toml`` with a ``[tool.stubpy]``
    table.  Relative ``targets`` and ``output_dir`` are
    resolved against the folder holding the file, so the result does not
    depend on the working directory.

    Parameters
    ----------
    start : str or os.PathLike, optional
        Folder (or file) to start the upward search from.  Defaults to ``"."``.

    Returns
    -------
    Config
        The file's options over the defaults, or ``Config()`` when no file
        is found.

    Raises
    ------
    ValueError
        If the file has an unknown key or an invalid value, or is not valid TOML.

    See Also
    --------
    find_config_file : Locate the file without reading it.
    Config.from_dict : Build a config from an already parsed table.

    Examples
    --------
    ``pyproject.toml``::

        [tool.stubpy]
        targets = ["src/mypkg"]
        modules = ["mypkg._native"]
        output_dir = "stubs"
        imports    = "stdlib"   # or "all" / "none" / ["mypkg"]

    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     _ = (pathlib.Path(folder) / "stubpy.toml").write_text('imports = "none"\\n')
    ...     load_config(folder).imports
    'none'
    """
    path = find_config_file(start)
    ruff = _ruff_line_length(path.parent if path is not None else Path(start))
    if path is None:
        return Config(line_length=ruff) if ruff is not None else Config()
    return _load(path, ruff)


def load_config_file(path: str | os.PathLike[str]) -> Config:
    """Load the stubpy configuration of one given file, without searching.

    Parameters
    ----------
    path : str or os.PathLike
        A ``stubpy.toml``, or a ``pyproject.toml`` (its ``[tool.stubpy]``
        table; none gives the defaults).

    Returns
    -------
    Config
        The file's options over the defaults.

    Raises
    ------
    ValueError
        If the file does not exist, has an unknown key or an invalid value,
        or is not valid TOML.

    See Also
    --------
    load_config : Find the nearest file and read it.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     file = pathlib.Path(folder) / "ci.toml"
    ...     _ = file.write_text('strict = true\\n')
    ...     load_config_file(file).strict
    True
    """
    file = Path(path)
    if not file.is_file():
        raise ValueError(f"{file}: config file not found")
    return _load(file, _ruff_line_length(file.parent))


def _load(path: Path, ruff: int | None) -> Config:
    """Read *path* (with ruff's line length as the fallback) into a Config, naming the file in errors."""
    try:
        raw = _read_table(path)
        if ruff is not None and "line_length" not in raw and "line-length" not in raw:
            raw = {**raw, "line_length": ruff}
        return Config.from_dict(_resolve_paths(raw, path.parent))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _ruff_line_length(start: Path) -> int | None:
    """``line-length`` from the nearest ``ruff.toml`` / ``.ruff.toml`` / ``pyproject.toml [tool.ruff]`` at or above
    *start*, or ``None``."""
    folder = start.resolve()
    if folder.is_file():
        folder = folder.parent
    for here in (folder, *folder.parents):
        for name in ("ruff.toml", ".ruff.toml", "pyproject.toml"):
            candidate = here / name
            if not candidate.is_file():
                continue
            try:
                data = parse_toml(candidate)
            except Exception:
                continue
            table = data if name != "pyproject.toml" else data.get("tool", {}).get("ruff")
            if isinstance(table, dict) and isinstance(table.get("line-length"), int):
                return int(table["line-length"])
    return None


def _resolve_paths(raw: dict[str, Any], base: Path) -> dict[str, Any]:
    """Return *raw* with relative ``targets`` / ``output_dir`` joined onto *base*."""
    out = dict(raw)
    for key in CONFIG_PATH_KEYS:
        value = out.get(key)
        if isinstance(value, str):
            out[key] = _join(base, value) if key in ("output_dir", "cache_dir") else [_join(base, value)]
        elif isinstance(value, list):
            out[key] = [_join(base, v) if isinstance(v, str) else v for v in value]
    if "docstrings" in out:
        out["docstrings"] = DocstringTargets.coerce(out["docstrings"]).resolved(str(base))
    return out


def _join(base: Path, value: str) -> str:
    return value if Path(value).is_absolute() else str(base / value)


def _stubpy_table(pyproject: Path) -> dict[str, Any] | None:
    """Return the ``[tool.stubpy]`` table of *pyproject*, or ``None``."""
    try:
        data = parse_toml(pyproject)
    except Exception:
        return None
    table = data.get("tool", {}).get("stubpy")
    return table if isinstance(table, dict) else None


def _read_table(path: Path) -> dict[str, Any]:
    """Return the stubpy options stored in *path*."""
    if path.name != PYPROJECT_FILE_NAME:
        try:
            data = parse_toml(path)
        except Exception as exc:
            raise ValueError(f"not valid TOML: {exc}") from exc
        if not isinstance(data, dict):
            return {}
        nested = data.get("tool", {}).get("stubpy") if isinstance(data.get("tool"), dict) else None
        if isinstance(nested, dict) and set(data) == {"tool"}:
            return nested
        return data
    return _stubpy_table(path) or {}
