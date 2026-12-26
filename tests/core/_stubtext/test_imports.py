"""Tests for stubpy.core._stubtext.imports."""
from __future__ import annotations

from stubpy.core._stubtext.imports import ImportSet, parse_entries

IGNORE = "# type: ignore[attr-defined]"


def test_an_entry_keeps_the_ignore_of_its_statements_first_line():
    entries = parse_entries(f"from os import (  {IGNORE}\n    sep as sep,\n    O_TTY_INIT as O_TTY_INIT,\n)")
    assert [e.type_ignore for e in entries] == [IGNORE, IGNORE]
    assert parse_entries("from os import sep")[0].type_ignore is None


def test_ignored_names_get_their_own_statement_with_the_comment():
    imports = ImportSet()
    imports.add("from os import sep as sep")
    imports.add(f"from os import O_TTY_INIT as O_TTY_INIT  {IGNORE}")
    assert imports.lines() == ["from os import sep as sep", f"from os import O_TTY_INIT as O_TTY_INIT  {IGNORE}"]


def test_a_plain_import_of_the_same_name_drops_the_ignore():
    imports = ImportSet()
    imports.add(f"from os import sep as sep  {IGNORE}")
    imports.add("from os import sep as sep")
    assert imports.lines() == ["from os import sep as sep"]


def test_a_wrapped_statement_carries_the_ignore_on_its_first_line():
    imports = ImportSet()
    imports.add_names("os", [])
    for i in range(12):
        imports.add(f"from os import O_FLAG_NUMBER_{i} as O_FLAG_NUMBER_{i}  {IGNORE}")
    (line,) = imports.lines()
    assert line.splitlines()[0] == f"from os import (  {IGNORE}"
