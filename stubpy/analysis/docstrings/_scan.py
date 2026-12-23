"""
The parts the per-style section scanners share: cleaned lines, entry bookkeeping and the unsure signal.
"""
from __future__ import annotations

import inspect
import textwrap
from dataclasses import dataclass

from .models import ParamDoc


class Unsure(Exception):
    """The docstring is not clean enough to edit safely."""


@dataclass
class Section:
    """Where one docstring documents parameters: the entries, and the line new entries go before."""
    entries: dict[str, ParamDoc]
    insert_at: int | None
    indent: str = ""


def lines_of(doc: str | None) -> list[str]:
    """*doc* cleaned and split into lines, as every scanner and the editor index them."""
    return inspect.cleandoc(doc).expandtabs(4).splitlines() if doc and doc.strip() else []


def trim(block: list[str]) -> tuple[str, ...]:
    """A description block dedented, without its surrounding blank lines."""
    text = textwrap.dedent("\n".join(block)).strip("\n")
    return tuple(text.splitlines()) if text else ()


def add_entry(entries: dict[str, ParamDoc], head: tuple[list[str], str] | None, body: list[str],
              first: str = "") -> None:
    """Record the entry *head* (names and type) with *body*; the first entry of a name wins."""
    if head is None:
        return
    description = (first, *trim(body)) if first else trim(body)
    for name in head[0]:
        entries.setdefault(name, ParamDoc(name, head[1].strip(), description))
