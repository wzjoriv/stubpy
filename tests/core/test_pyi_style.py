"""ruff's stub layout applied to a finished stub."""
from __future__ import annotations

import ast

from stubpy.core._stubtext.pyi_style import pyi_style


def test_double_quotes_unless_the_string_holds_one():
    assert pyi_style("x: Literal['a', 'b']\ny: str = 'say \"hi\"'\n") == "x: Literal[\"a\", \"b\"]\ny: str = 'say \"hi\"'\n"


def test_empty_class_body_on_one_line():
    assert pyi_style("class E(Exception):\n    ...\n") == "class E(Exception): ...\n"


def test_no_blank_line_between_top_level_defs_one_around_classes():
    text = "def f(): ...\n\ndef g(): ...\nclass A:\n    x: int\nX: int\n"
    assert pyi_style(text) == "def f(): ...\ndef g(): ...\n\nclass A:\n    x: int\n\nX: int\n"


def test_class_body_spacing():
    text = "class A:\n    def m(self): ...\n\n    def n(self): ...\n    class B:\n        y: int\n    def o(self): ...\n"
    assert pyi_style(text) == ("class A:\n    def m(self): ...\n    def n(self): ...\n    class B:\n        y: int\n\n"
                               "    def o(self): ...\n")


def test_comments_between_statements_keep_their_gap():
    text = "def f(): ...\n# stubpy: manual begin\n\ndef g(): ...\n"
    assert pyi_style(text) == text


def test_long_union_is_parenthesized_and_long_lists_explode():
    union = "X: TypeAlias = " + " | ".join(f"Type{i}" for i in range(15)) + "\n"
    out = pyi_style(union)
    assert out.startswith("X: TypeAlias = (\n") and "    | Type14\n)" in out
    names = "__all__ = [" + ", ".join(f'"name{i}"' for i in range(15)) + "]\n"
    assert pyi_style(names).startswith('__all__ = [\n    "name0",\n')
    ast.parse(out)


def test_long_import_wraps():
    line = "from pkg.module import " + ", ".join(f"name{i}" for i in range(15)) + "\n"
    assert pyi_style(line).startswith("from pkg.module import (\n    name0,\n")


def test_blank_line_after_a_top_level_def_with_a_docstring_body():
    text = 'def f() -> None:\n    """Doc."""\ndef g() -> None: ...\ndef h() -> None: ...\n'
    assert pyi_style(text) == 'def f() -> None:\n    """Doc."""\n\ndef g() -> None: ...\ndef h() -> None: ...\n'
