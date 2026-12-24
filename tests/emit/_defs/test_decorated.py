"""Tests for :mod:`stubpy.emit._defs.decorated`."""
from __future__ import annotations

import pytest

from stubpy.emit._defs.decorated import callable_parts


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
