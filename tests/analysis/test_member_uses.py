"""Private member reads collected from a module's tree, with what their receivers are."""
from __future__ import annotations

import ast

from stubpy.analysis.member_uses import member_uses


def _uses(code: str) -> list[tuple[str, str, str]]:
    return [(u.kind, u.receiver, u.name) for u in member_uses(ast.parse(code))]


def test_self_and_cls_name_the_enclosing_class():
    code = ("class Outer:\n    class Sub(Base):\n        def f(self):\n            self._a()\n"
            "        @classmethod\n        def g(cls):\n            cls._b\n")
    assert _uses(code) == [("self", "Outer.Sub", "_a"), ("self", "Outer.Sub", "_b")]


def test_super_and_closures_see_the_method_receiver():
    code = "class A(B):\n    def f(self):\n        super()._a()\n        def inner():\n            return self._b\n"
    assert _uses(code) == [("super", "A", "_a"), ("self", "A", "_b")]


def test_annotations_and_constructors_type_local_names():
    code = ("def f(r: 'Reg | None', q: Optional[pkg.Reg], s: Box[int]):\n    t = Reg()\n"
            "    r._a; q._b; s._c; t._d\n")
    assert _uses(code) == [("type", "Reg", "_a"), ("type", "pkg.Reg", "_b"), ("type", "Box", "_c"),
                           ("type", "Reg", "_d")]


def test_module_names_and_self_attributes():
    code = "REG._a\nmod.REG._b\nclass A:\n    def f(self):\n        self.store._c\n"
    assert _uses(code) == [("name", "REG", "_a"), ("name", "mod.REG", "_b"), ("self_attr", "A:store", "_c")]


def test_unknown_receivers_dunders_and_mangled_names_are_skipped():
    code = ("def f(x, *a):\n    y = make() if x else other()\n    for z in x:\n        z._a\n"
            "    x._b; y._c; a._d; g()._e; obj.__dunder__; obj.__mangled\n"
            "class A:\n    @staticmethod\n    def h(self):\n        self._f\n")
    assert _uses(code) == []


def test_a_name_bound_two_ways_is_unknown():
    assert _uses("def f():\n    r = A()\n    r = B()\n    r._x\n") == []


def test_definitions_without_a_private_read_on_their_lines_are_skipped_alike():
    code = "class A(B):\n    def f(self):\n        return 1\n    def g(self):\n        self._x\ndef h(r: R):\n    r._y\n"
    assert member_uses(ast.parse(code), code) == member_uses(ast.parse(code))
