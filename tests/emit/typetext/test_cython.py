"""Cython pure Python mode types are written as the Python types they convert to."""
import pytest

from stubpy.emit.typetext._cython import c_type, pure_cython_text
from tests.conftest import make_stub_ctx

CY = frozenset({"cython"})


@pytest.mark.parametrize("name, expected", [
    ("int", "int"), ("Py_ssize_t", "int"), ("uchar", "int"), ("slonglong", "int"), ("size_t", "int"),
    ("float", "float"), ("double", "float"), ("longdouble", "float"), ("doublecomplex", "complex"),
    ("bint", "bool"), ("void", "None"), ("p_int", None), ("pointer", None),
])
def test_c_type(name, expected):
    assert c_type(name) == expected


@pytest.mark.parametrize("text, expected", [
    ("cython.int", ("int", set())),
    ("cython.float[:, :, ::1]", ("Buffer", {"Buffer"})),
    ("cython.double[:]", ("Buffer", {"Buffer"})),
    ("cython.p_int", ("Incomplete", {"Incomplete"})),
    ("cython.pointer(cython.int)", ("Incomplete", {"Incomplete"})),
    ("cython.int[4]", ("Incomplete", {"Incomplete"})),
    ("list[cython.bint] | None", ("list[bool] | None", set())),
    ("other.int", ("other.int", set())),
])
def test_pure_cython_text(text, expected):
    assert pure_cython_text(text, CY) == expected


def _stub(source: str, **cfg) -> str:
    return make_stub_ctx(source, imports="none", **cfg)[0]


def test_module_importing_cython_gets_python_types():
    stub = _stub("""
        import cython

        LIMIT: cython.Py_ssize_t = 8

        def fill(out: cython.float[:, ::1], n: cython.int, flag: cython.bint = True) -> cython.double: ...
        def raw(p: cython.p_char) -> cython.void: ...
    """)
    assert "def fill(out: Buffer, n: int, flag: bool = True) -> float: ..." in stub
    assert "def raw(p: Incomplete) -> None: ..." in stub and "LIMIT: int" in stub
    assert "from typing_extensions import Buffer" in stub and "from _typeshed import Incomplete" in stub
    assert "cython" not in stub


def test_alias_of_cython_is_mapped():
    stub = _stub("""
        import cython as cy

        def f(x: cy.double, y: cy.uint) -> cy.bint: ...
    """)
    assert "def f(x: float, y: int) -> bool: ..." in stub and "cy" not in stub.replace("def f", "")


def test_a_cython_name_that_is_not_the_module_is_left_alone():
    stub = _stub("""
        from mylib import cython

        def f(x: cython.int) -> None: ...
    """)
    assert "def f(x: cython.int) -> None: ..." in stub and "from mylib import cython" in stub


def test_cython_stays_imported_while_a_default_still_names_it():
    stub = _stub("""
        import types
        import cython

        def f(x: cython.int, m: types.ModuleType = cython) -> None: ...
    """)
    assert "def f(x: int, m: types.ModuleType = cython) -> None: ..." in stub and "import cython" in stub
