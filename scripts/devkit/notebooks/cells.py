"""Splitting a ``# %%`` lesson script into markdown and code cells."""

from __future__ import annotations

import ast

__all__ = ["cells_of", "first_heading", "heading"]

MARKER = "# %%"
MARKDOWN_TAG = "[markdown]"


def _docstring_split(text: str) -> tuple[str | None, str]:
    """The module docstring of *text* (or None) and the code after it."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, text
    first = tree.body[0] if tree.body else None
    if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str) and first.end_lineno is not None):
        rest = text.splitlines(keepends=True)[first.end_lineno:]
        return ast.get_docstring(tree), "".join(rest)
    return None, text


def _markdown(lines: list[str]) -> str:
    """Comment lines of a ``# %% [markdown]`` cell without their leading ``#``."""
    out = []
    for line in lines:
        stripped = line.rstrip("\n")
        if stripped.startswith("# "):
            out.append(stripped[2:])
        elif stripped.startswith("#"):
            out.append(stripped[1:])
        else:
            out.append(stripped)
    return "\n".join(out).strip("\n")


def cells_of(text: str) -> list[tuple[str, str]]:
    """Split a script into ``(kind, source)`` cells: ``"markdown"`` or ``"code"``.

    The module docstring becomes the first markdown cell. ``# %%`` starts a code cell (text after the
    marker on that line is kept as a comment) and ``# %% [markdown]`` a markdown cell written as comments.
    A script without markers is one code cell. Empty cells are dropped.
    """
    doc, code = _docstring_split(text)
    cells: list[tuple[str, str]] = [("markdown", doc.strip())] if doc and doc.strip() else []
    kind, block = "code", []

    def close() -> None:
        body = _markdown(block) if kind == "markdown" else "".join(block).strip("\n")
        if body.strip():
            cells.append((kind, body))

    for line in code.splitlines(keepends=True):
        if line.startswith(MARKER):
            close()
            title = line[len(MARKER):].strip()
            kind = "markdown" if title.startswith(MARKDOWN_TAG) else "code"
            block = [] if kind == "markdown" or not title else [f"# {title}\n"]
            continue
        block.append(line)
    close()
    return cells


def first_heading(cells: list[tuple[str, str]]) -> str:
    """The first Markdown ``#`` heading among *cells* (without the hashes), or an empty string."""
    for kind, source in cells:
        if kind == "markdown":
            for line in source.splitlines():
                if line.startswith("#"):
                    return line.lstrip("#").strip()
    return ""


def heading(text: str) -> str:
    """The first Markdown ``#`` heading of a script's cells (without the hashes), or an empty string."""
    return first_heading(cells_of(text))

