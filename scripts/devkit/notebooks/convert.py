"""Lesson script -> notebook: the nbformat 4 dict, its links (to notebooks, and the ``Next:`` cell), comparing cells."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cells import cells_of, heading
from .links import lesson_of, relinked
from .settings import DEFAULT_KERNEL, Settings

__all__ = ["notebook", "notebook_of", "sources", "with_next"]

NBFORMAT = 4
NBFORMAT_MINOR = 5


def notebook_of(text: str, kernel: str = DEFAULT_KERNEL,
                resolve: Callable[[str], str | None] | None = None) -> dict[str, Any]:
    """An nbformat 4 notebook (as a dict, no outputs) for a script, with stable cell ids.

    *resolve*, when given, rewrites the relative links of markdown cells (see :func:`relinked`).
    """
    cells = []
    for index, (kind, source) in enumerate(cells_of(text)):
        if kind == "markdown" and resolve is not None:
            source = relinked(source, resolve)
        cell: dict[str, Any] = {"cell_type": kind, "id": f"cell-{index}", "metadata": {}, "source": source}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return {
        "cells": cells,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": kernel},
                     "language_info": {"name": "python"}},
        "nbformat": NBFORMAT,
        "nbformat_minor": NBFORMAT_MINOR,
    }


def sources(notebook: dict[str, Any]) -> list[tuple[str, str]]:
    """The ``(kind, source)`` of every cell, sources joined, for comparing notebooks without their outputs."""
    out = []
    for cell in notebook.get("cells", []):
        source = cell.get("source", "")
        out.append((cell.get("cell_type", ""), "".join(source) if isinstance(source, list) else source))
    return out


def dump(notebook: dict[str, Any]) -> str:
    return json.dumps(notebook, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def with_next(s: Settings, built: dict[str, Any], script: Path, resolve: Callable[[str], str | None]) -> dict[str, Any]:
    """*built* plus a last cell ``Next: [title](link)`` to the following lesson, when ``next_links`` is on."""
    order = s.scripts(None)
    if not s.next_links or script not in order or script == order[-1]:
        return built
    following = order[order.index(script) + 1]
    title = heading(following.read_text(encoding="utf-8")) or following.stem
    link = Path(os.path.relpath(following, script.parent)).as_posix()
    source = relinked(f"Next: [{title}]({link})", resolve)
    built["cells"].append({"cell_type": "markdown", "id": f"cell-{len(built['cells'])}", "metadata": {},
                           "source": source})
    return built


def notebook(s: Settings, script: Path) -> dict[str, Any]:
    """The cells of *script*; with ``link_notebooks``, links to sibling scripts point at their notebooks."""
    def resolve(link: str) -> str | None:
        linked = lesson_of(s, script, link)
        if linked is None:
            return None
        return Path(os.path.relpath(s.target(linked), s.target(script).parent)).as_posix()

    built = notebook_of(script.read_text(encoding="utf-8"), s.kernel, resolve if s.link_notebooks else None)
    return with_next(s, built, script, resolve)
