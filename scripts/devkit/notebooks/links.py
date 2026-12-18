"""Relative Markdown links between lessons: rewriting, finding the lesson a link names, checking they exist."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import unquote

from .cells import cells_of
from .settings import Settings

__all__ = ["broken", "lesson_of", "relinked"]

_LINK = re.compile(r"(\]\()([^)\s#]+)((?:#[^)\s]*)?(?:\s+\"[^\"]*\")?\))")


def relinked(source: str, resolve: Callable[[str], str | None]) -> str:
    """Rewrite the target of each Markdown link ``[text](target)`` in *source* with ``resolve(target)``.

    *resolve* returns the new target, or None to leave the link alone. A ``#fragment`` and a link title
    after the target are kept. Absolute URLs (anything with a scheme) are never passed to *resolve*.
    """
    def swap(match: re.Match[str]) -> str:
        target = match.group(2)
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target) or target.startswith(("/", "#")):
            return match.group(0)
        new = resolve(target)
        return match.group(0) if new is None else f"{match.group(1)}{new}{match.group(3)}"

    return _LINK.sub(swap, source)


def lesson_of(s: Settings, script: Path, link: str) -> Path | None:
    """The lesson script a relative *link* from *script* names: the script, or a folder holding only one."""
    known = {p.resolve() for p in s.scripts(None)}
    linked = (script.parent / unquote(link)).resolve()
    if linked in known:
        return linked
    inside = [p for p in known if p.parent == linked] if linked.is_dir() else []
    return inside[0] if len(inside) == 1 else None


def broken(script: Path) -> list[str]:
    """Relative link targets in the markdown cells of *script* that do not exist on disk."""
    missing: list[str] = []

    def look(link: str) -> None:
        if not (script.parent / unquote(link)).exists():
            missing.append(link)

    for kind, source in cells_of(script.read_text(encoding="utf-8")):
        if kind == "markdown":
            relinked(source, look)
    return missing
