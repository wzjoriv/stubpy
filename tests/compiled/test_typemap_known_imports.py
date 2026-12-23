"""The compiled type mapper keeps names a hand-written stub imports instead of guessing a module."""
from __future__ import annotations

from stubpy.compiled.typemap import TypeMapper


def test_known_alias_import_is_kept():
    mapper = TypeMapper("pkg._ext", set(), {"npt": "import numpy.typing as npt"})
    assert mapper("npt.NDArray") == "npt.NDArray"
    assert mapper.imports == {"npt": "import numpy.typing as npt"}


def test_module_imported_through_another_module_is_imported_directly():
    mapper = TypeMapper("pkg._ext", set(), {"abc_mod": "from importlib import abc as abc_mod"})
    mapper("abc_mod.Loader")
    assert mapper.imports == {"abc_mod": "import importlib.abc as abc_mod"}


def test_unknown_root_is_any_instead_of_an_import_that_cannot_resolve():
    mapper = TypeMapper("pkg._ext")
    assert mapper("npt.NDArray") == "Any"
    assert "npt" not in mapper.imports


def test_foreign_type_alias_becomes_an_import():
    import sys

    import pytest

    if sys.version_info < (3, 12):
        pytest.skip("TypeAliasType needs Python 3.12")
    from typing import TypeAliasType

    from stubpy.compiled.introspect import _foreign_type_alias

    alias = TypeAliasType("Grid", list[int])
    alias_home = alias.__module__
    assert _foreign_type_alias("Grid", alias, "pkg._ext") == f"from {alias_home} import Grid"
    assert _foreign_type_alias("Other", alias, "pkg._ext") is None
    assert _foreign_type_alias("Grid", alias, alias_home) is None


def test_quoted_annotation_is_unwrapped_and_its_name_imported_from_the_sibling_stub():
    mapper = TypeMapper("pkg._libs.lib", set(), {"ArrayLike": "from pandas._typing import ArrayLike"})
    assert mapper("'ArrayLike'") == "ArrayLike" and mapper("list['ArrayLike']") == "list[ArrayLike]"
    assert mapper.imports["ArrayLike"] == "from pandas._typing import ArrayLike"


def test_literal_values_stay_strings():
    mapper = TypeMapper("pkg.mod")
    assert mapper("Literal['a', 'b']") == "Literal['a', 'b']"
    assert mapper("typing.Literal['x'] | None") == "Literal['x'] | None"


def test_unknown_bare_name_still_becomes_any():
    assert TypeMapper("pkg.mod")("'Missing'") == "Any"


def test_annotated_metadata_and_call_arguments_keep_their_strings():
    mapper = TypeMapper("pkg.mod", set(), {"ArrayLike": "from x import ArrayLike"})
    assert mapper("Annotated[list[float], 'FixedSize(3)']") == "Annotated[list[float], 'FixedSize(3)']"
    assert mapper("Annotated['ArrayLike', dict(order='C')]") == "Annotated[ArrayLike, dict(order='C')]"


def test_class_only_imported_from_a_pure_python_twin_is_imported_from_its_public_module(monkeypatch):
    import sys
    import types

    impl, public = types.ModuleType("_pyclockwork"), types.ModuleType("clockwork")
    Tick = type("Tick", (), {"__module__": "_pyclockwork"})
    impl.Tick = public.Tick = Tick
    monkeypatch.setitem(sys.modules, "_pyclockwork", impl)
    monkeypatch.setitem(sys.modules, "clockwork", public)
    mapper = TypeMapper("pkg._ext", {"Tick"}, namespace={"Tick": Tick})
    assert mapper("Tick") == "Tick"
    assert mapper.imports == {"Tick": "from clockwork import Tick"}
