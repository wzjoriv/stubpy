"""Signature layout by width: one line when it fits, one parameter per line when not, never an invalid stub."""
from __future__ import annotations

import ast

import pytest

from stubpy.core._stubtext.wrap import fit_signatures

LONG = ("class C:\n    def method(self, a_really_long_parameter_name: dict[str, list[tuple[int, int]]] = {}, "
        "b: int = 1) -> None: ...\n\ndef f(x: \"a, b\", y: int) -> None: ...\n")


def test_multi_line_signature_that_fits_is_joined():
    text = "def f(\n    a: int,\n    b: int,\n    c: int,\n) -> int: ...\n"
    assert fit_signatures(text, 88) == "def f(a: int, b: int, c: int) -> int: ...\n"


def test_long_signature_is_split_one_parameter_per_line():
    out = fit_signatures(LONG, 30)
    assert "        a_really_long_parameter_name: dict[str, list[tuple[int, int]]] = {},\n" in out
    assert '    x: "a, b",\n    y: int,\n' in out


@pytest.mark.parametrize("width", [1, 10, 40, 88, 200])
def test_any_width_gives_a_valid_stub(width):
    ast.parse(fit_signatures(LONG, width))


def test_signatures_with_comments_are_left_alone():
    text = "def f(\n    a,  # type: int\n    b,\n) -> None: ...\n"
    assert fit_signatures(text, 88) == text


def test_width_zero_changes_nothing():
    assert fit_signatures(LONG, 0) == LONG
