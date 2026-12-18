"""
Where the devkit works: the repository root and the scripts folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

__all__ = ["DEVKIT", "SCRIPTS", "ROOT", "PYPROJECT", "find_root", "shown"]

#: Folders an installed package lives in: a project found above them is the venv's, not the devkit's
_INSTALLED = frozenset({"site-packages", "dist-packages"})


def find_root(start: Path) -> Path:
    """The first of ``start`` and its parents that holds a ``pyproject.toml``.

    Raises ``FileNotFoundError`` when none does.
    """
    for folder in (start, *start.parents):
        if (folder / "pyproject.toml").is_file():
            return folder
    raise FileNotFoundError(f"no pyproject.toml in {start} or any folder above it")


def _installed(path: Path) -> bool:
    return not _INSTALLED.isdisjoint(path.parts)


def _main_folder() -> Path | None:
    """The folder of the script Python runs (``scripts/dev.py``), unless it is an installed program's."""
    main = getattr(sys.modules.get("__main__"), "__file__", None)
    if not main:
        return None
    folder = Path(main).resolve().parent
    return None if _installed(folder) else folder


def _locate(devkit: Path) -> tuple[Path, Path]:
    """``(SCRIPTS, ROOT)``: the project a copy sits in (``scripts/devkit``), else the running script's, else the
    working directory's. The search starts at the copy's parent so the devkit's own ``pyproject.toml`` is skipped."""
    starts = [] if _installed(devkit) else [devkit.parent]
    main = _main_folder()
    if main is not None:
        starts.append(main)
    for start in starts:
        try:
            return start, find_root(start)
        except FileNotFoundError:
            continue
    try:
        root = find_root(Path.cwd())
    except FileNotFoundError:  # reported by config.pyproject() when a command needs it
        root = Path.cwd()
    return root / "scripts", root


#: This package
DEVKIT = Path(__file__).resolve().parent
#: The folder of ``dev.py`` and the project's own tools (``scripts``), and the repository root
SCRIPTS, ROOT = _locate(DEVKIT)
PYPROJECT = ROOT / "pyproject.toml"


def shown(path: Path) -> Path:
    """``path`` relative to the repository root when it lies inside it (for messages)."""
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
