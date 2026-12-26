"""Tests for :mod:`stubpy.emit._defs.decorated`."""
from __future__ import annotations

import pytest

from stubpy.emit._defs.decorated import callable_alias, callable_parts
from stubpy.resolve.static import SourceIndex


@pytest.mark.parametrize(("text", "parts"), [
    ("Callable[Concatenate[S, P], S]", (("S",), "P", "S")),
    ("collections.abc.Callable[Concatenate[S, int, P], list[S]]", (("S", "int"), "P", "list[S]")),
    ("Callable[P, Awaitable[R]]", ((), "P", "Awaitable[R]")),
])
def test_a_paramspec_callable_splits_into_prefix_spec_and_return(text, parts):
    assert callable_parts(text) == parts


@pytest.mark.parametrize("text", ["Callable[[int], str]", "Callable[..., str]", "Callable", "F", None, "Callable[P"])
def test_anything_else_has_no_parts(text):
    assert callable_parts(text) is None


def test_a_callable_alias_is_found_through_imports(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "_t.py").write_text(
        "from typing import Callable, TypeVar\nT = TypeVar('T')\nTint = Callable[..., None]\n"
        "Gen = Callable[..., T]\nNum = int\n")
    (tmp_path / "pkg" / "use.py").write_text("from ._t import Tint, Gen, Num\n")
    index = SourceIndex()
    use = index.module_at(tmp_path / "pkg" / "use.py")
    assert callable_alias(index, use, "Tint")
    assert not callable_alias(index, use, "Gen") and not callable_alias(index, use, "Num")
