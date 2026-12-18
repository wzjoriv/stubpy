"""The last gate: a finished stub never names something it does not bind."""
from __future__ import annotations

import pytest

from stubpy.core._stubtext.unbound import LastGateWarning, bind_or_replace, bound_stub
from stubpy.state.context import StubContext


def test_type_positions_become_incomplete_and_defaults_ellipsis():
    text, names = bind_or_replace("def f(x: Gone, y: int = nan) -> list[Gone]: ...\n")
    assert text == "def f(x: Incomplete, y: int = ...) -> list[Incomplete]: ...\n" and names == ["Gone", "nan"]


def test_attribute_chains_with_an_unbound_root_are_replaced_whole():
    text, _ = bind_or_replace("x: descriptor_pb2.FileDescriptorProto\n")
    assert text == "x: Incomplete\n"


def test_header_imports_builtins_and_local_definitions_count_as_bound():
    body = "class A: ...\ndef f(a: A, b: np.ndarray, c: str) -> A: ...\n"
    assert bind_or_replace(body, "import numpy as np") == (body, [])


def test_aliases_assignments_bases_and_decorators():
    text, names = bind_or_replace("X: TypeAlias = Gone | int\ny = gone\nclass C(Base): ...\n@deco\ndef g() -> None: ...\n",
                                  "from typing import TypeAlias")
    assert text == "X: TypeAlias = Incomplete | int\ny: Incomplete\nclass C(Incomplete): ...\ndef g() -> None: ...\n"
    assert names == ["Base", "Gone", "deco", "gone"]


def test_star_imports_leave_the_text_alone():
    body = "def f(x: Anything) -> None: ...\n"
    assert bind_or_replace(body, "from m import *") == (body, [])


def test_non_ascii_text_keeps_its_offsets():
    text, _ = bind_or_replace("def f(é: Gone = 'ü') -> None: ...\n")
    assert text == "def f(é: Incomplete = 'ü') -> None: ...\n"


def test_member_a_closed_stub_class_lacks_is_replaced():
    text, names = bind_or_replace("class Outer:\n    x: int\ndef f() -> Outer.Inner: ...\ndef g() -> Outer.x: ...\n")
    assert "def f() -> Incomplete: ..." in text and "def g() -> Outer.x: ..." in text and names == ["Outer"]


def test_member_of_a_class_with_bases_is_left_alone():
    body = "class Base: ...\nclass Child(Base): ...\ndef h() -> Child.Inherited: ...\n"
    assert bind_or_replace(body) == (body, [])


def test_a_replacement_is_reported_as_a_stubpy_bug_but_the_stub_stays_valid():
    ctx = StubContext()
    with pytest.warns(LastGateWarning, match="Gone"):
        _, body = bound_stub("def f() -> Gone: ...\n", lambda _: "", ctx, "m.py")
    assert body == "def f() -> Incomplete: ...\n"
    assert any("cannot bind" in d.message for d in ctx.diagnostics)


def test_nothing_to_replace_warns_nothing(recwarn):
    bound_stub("def f() -> int: ...\n", lambda _: "", StubContext(), "m.py")
    assert not recwarn.list
