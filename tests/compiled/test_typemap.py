"""Qualified binding type names mapped to stub annotations and imports."""
from __future__ import annotations

import importlib.machinery
import json
import json.decoder  # noqa: F401 - the module the mapper finds
import sys
import types

import pytest

from stubpy.compiled.signatures import normalize_type, parse_signature
from stubpy.compiled.typemap import TypeMapper, portable_annotation


@pytest.fixture
def mapper() -> TypeMapper:
    return TypeMapper("pkg._ext", {"Mode", "Light", "Sequence"})


def test_own_module_names_are_bare(mapper):
    assert mapper("pkg._ext.Mode") == "Mode"
    assert mapper("pkg._ext.Light.Kind") == "Light.Kind"
    assert mapper.imports == {}


def test_typing_names_become_bare_with_imports(mapper):
    assert mapper("typing.SupportsFloat | typing.SupportsIndex") == "SupportsFloat | SupportsIndex"
    assert mapper.imports["SupportsIndex"] == "from typing import SupportsIndex"


def test_collections_abc_name_clashing_with_a_local_stays_qualified(mapper):
    assert mapper("collections.abc.Sequence[float]") == "collections.abc.Sequence[float]"
    assert mapper.imports["collections"] == "import collections.abc"


def test_other_modules_stay_qualified(mapper):
    assert mapper("numpy.typing.NDArray[numpy.float32]") == "numpy.typing.NDArray[numpy.float32]"
    assert mapper.imports == {"numpy": "import numpy.typing\nimport numpy"}


def test_module_imports_are_keyed_by_the_name_they_bind_as_in_a_source(mapper):
    from stubpy.analysis.imports import scan_import_statements

    mapper("json.JSONDecodeError | json.decoder.JSONDecoder")
    assert mapper.imports == scan_import_statements("import json\nimport json.decoder")


def test_a_class_the_module_imported_from_its_package_is_imported_relatively():
    home = types.ModuleType("pkg.shapes")
    Shape = type("Shape", (), {"__module__": "pkg.shapes"})
    home.Shape = Shape
    sys.modules["pkg.shapes"] = home
    try:
        mapper = TypeMapper("pkg._ext", {"Shape"}, namespace={"Shape": Shape})
        assert mapper("Shape") == "Shape"
        assert mapper.imports == {"Shape": "from .shapes import Shape"}
    finally:
        del sys.modules["pkg.shapes"]


def test_a_class_its_hand_stub_imports_by_its_own_name_is_bare():
    mapper = TypeMapper("pkg._ext", known_imports={"datetime": "from datetime import datetime"})
    assert mapper("datetime.datetime") == "datetime"
    assert mapper.imports == {"datetime": "from datetime import datetime"}


def test_builtins_prefix_dropped(mapper):
    assert mapper("builtins.int") == "int"


def test_unknown_bare_names_become_any(mapper):
    assert mapper("list[Py_UCS4]") == "list[Any]"


def test_annotated_metadata_kept(mapper):
    assert mapper('typing.Annotated[list[float], "FixedSize(3)"]') == "Annotated[list[float], 'FixedSize(3)']"


def test_garbage_is_none(mapper):
    assert mapper("not valid [") is None and mapper(None) is None


def test_portable_annotation():
    assert portable_annotation("typing.Optional[int]") == "Optional[int]"
    assert portable_annotation("numpy.ndarray") is None


class TestBindingTypeText:
    def test_nanobind_ndarray(self):
        text = "numpy.ndarray[dtype=float32, shape=(*, *, 4), order='C', device='cpu']"
        assert normalize_type(text) == "numpy.typing.NDArray[numpy.float32]"
        assert normalize_type("ndarray[shape=(*, 2)]") == "numpy.typing.NDArray[typing.Any]"
        assert normalize_type("list[numpy.ndarray]") == "list[numpy.ndarray]"

    def test_cython_memoryview_and_void(self):
        parsed = parse_signature("fill(float[:, :, ::1] out, double[::1] w, int n=2) -> void")
        assert parsed is not None
        assert parsed[1].render() == "(out: typing_extensions.Buffer, w: typing_extensions.Buffer, n: int = 2) -> None"

    def test_owner_qualified_cython_method(self):
        from stubpy.compiled.signatures import docstring_signatures, strip_signature_lines

        doc = "Lut.sample(self, double t, int spread=PAD) -> tuple\n\nThe color at t."
        sigs = docstring_signatures("sample", doc)
        assert [s.names for s in sigs] == [("self", "t", "spread")]
        assert strip_signature_lines("sample", doc) == "The color at t."


def test_a_submodule_the_extension_builds_stays_qualified_without_an_import():
    namespace = {"__name__": "pkg._ext", "errors": types.ModuleType("errors"), "json": json}
    m = TypeMapper("pkg._ext", {"errors", "json"}, namespace=namespace)
    assert m("errors._Reason") == "errors._Reason" and m.imports == {}
    assert m("json.JSONDecoder") == "json.JSONDecoder" and m.imports == {"json": "import json"}


def test_a_bare_submodule_another_extension_builds_is_imported_from_its_home(monkeypatch):
    errors = types.ModuleType("errors_fake")
    ext = types.ModuleType("pkg_fake._ext")
    ext.__file__ = "/nowhere/_ext" + importlib.machinery.EXTENSION_SUFFIXES[0]
    ext.errors_fake = errors
    monkeypatch.setitem(sys.modules, "pkg_fake._ext", ext)
    m = TypeMapper("pkg_fake._other")
    assert m("errors_fake._Reason | None") == "pkg_fake._ext.errors_fake._Reason | None"
    assert m.imports == {"pkg_fake": "import pkg_fake._ext.errors_fake"}
