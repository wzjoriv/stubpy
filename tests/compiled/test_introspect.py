"""Symbol tables and stubs built from fake compiled modules."""
from __future__ import annotations

import ast
import collections
import decimal  # noqa: F401 - the module a hidden signature names
import types

import pytest

from stubpy.analysis.symbols import ClassSymbol, FunctionSymbol, OverloadGroup, VariableSymbol
from stubpy.compiled.introspect import build_compiled_table
from stubpy.compiled.introspect._values import value_type
from stubpy.compiled.typemap import TypeMapper
from stubpy.config import Config
from stubpy.core._compiled import render_live_module
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Level

from .fakes import FakeBuiltin, Widget, fake_module


def _render(module: types.ModuleType | None = None, **config: object) -> tuple[str, StubContext]:
    ctx = StubContext(config=Config(**config))
    text = render_live_module(module or fake_module(), ctx)
    ast.parse(text)
    return text, ctx


@pytest.fixture(scope="module")
def stub() -> str:
    return _render()[0]


def _block(text: str, header: str) -> str:
    """The lines of the class or def that starts with *header*, up to the next top-level statement."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header))
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i][0].isspace()
                and not lines[i].startswith(")")), len(lines))
    return "\n".join(lines[start:end])


class TestTable:
    def test_symbol_kinds(self):
        table = build_compiled_table(fake_module()).table
        assert isinstance(table.get("Widget"), ClassSymbol)
        assert isinstance(table.get("area"), FunctionSymbol)
        assert isinstance(table.get("blur"), OverloadGroup)
        assert isinstance(table.get("COUNT"), VariableSymbol)

    def test_symbols_have_no_live_objects(self):
        table = build_compiled_table(fake_module()).table
        assert table.get("Widget").live_type is None
        assert table.get("area").live_func is None

    def test_modules_and_imported_callables_are_skipped(self):
        table = build_compiled_table(fake_module()).table
        assert "np" not in table and "imported" not in table

    def test_private_names_are_hidden(self):
        table = build_compiled_table(fake_module()).table
        assert "_private" not in table and "_private" in table.hidden_names()
        assert "_private" in build_compiled_table(fake_module(), include_private=True).table

    def test_all_is_respected(self):
        built = build_compiled_table(fake_module(__all__=["area"]))
        assert built.all_names == ["area"]
        assert built.table.all_names() == ["area"]

    def test_imports_are_collected(self):
        imports = build_compiled_table(fake_module()).imports
        assert set(imports["numpy"].splitlines()) == {"import numpy", "import numpy.typing"}  # keyed as a source's
        assert imports["SupportsFloat"] == "from typing import SupportsFloat"


    def test_an_import_is_recorded_only_for_a_written_line(self):
        hidden = FakeBuiltin("_hidden", "_hidden(when: decimal.Decimal) -> None")
        text, ctx = _render(fake_module(_hidden=hidden))
        assert ctx.import_map["decimal"] == "import decimal"
        assert "decimal" not in ctx.extra_imports and "decimal" not in text


class TestFunctions:
    def test_text_signature_keeps_positional_only(self, stub):
        assert "def area(points, /): ..." in stub

    def test_pybind_overloads(self, stub):
        assert stub.count("def blur(") == 2
        assert "@overload\ndef blur(" in stub
        assert "std: SupportsFloat" in stub and "numpy.typing.NDArray[numpy.float32]" in stub

    def test_nanobind_signature_keyword_only_and_default(self, stub):
        block = _block(stub, "def over(")
        assert "*," in block and "opacity: float = 1.0" in block
        assert "dst: numpy.typing.NDArray[numpy.float32]" in block

    def test_cython_c_types(self, stub):
        assert "a: float" in _block(stub, "def lerp(") and "-> float" in _block(stub, "def lerp(")
        fill = _block(stub, "def fill(")
        assert "out: Buffer" in fill and "value: int" in fill and "-> None" in fill
        assert "from typing_extensions import Buffer" in stub

    def test_unknown_signature_is_generic_with_info(self):
        text, ctx = _render()
        assert "def opaque(*args: Any, **kwargs: Any) -> Any: ..." in text
        assert any(d.level is Level.INFO and d.symbol == "opaque" for d in ctx.diagnostics)

    def test_hint_signature_wins(self, stub):
        assert "def hinted(x: float) -> float: ..." in stub

    def test_docstrings_without_signature_lines(self):
        text, _ = _render(include_docstrings=True)
        assert '"""Shoelace area."""' in text
        assert '"""Interpolate."""' in text
        assert "lerp(double" not in text


class TestClasses:
    def test_constructor_overloads(self, stub):
        widget = _block(stub, "class Widget")
        assert widget.count("def __init__(") == 2
        assert "def __init__(self) -> None: ..." in widget
        assert "size: SupportsInt" in widget and "mode: Mode = Mode.FAST" in widget

    def test_methods_drop_the_typed_receiver(self, stub):
        assert "def resize(self, w: int, h: int) -> Widget: ..." in stub

    def test_static_method(self, stub):
        assert "@staticmethod\n    def make(n: int = 3) -> Widget: ..." in stub

    def test_read_only_and_writable_properties(self, stub):
        widget = _block(stub, "class Widget")
        assert "def width(self) -> int: ..." in widget
        assert "@width.setter" not in widget
        assert "@height.setter" in widget and "def height(self, value: SupportsFloat) -> None" in widget

    def test_member_descriptor_is_writable(self, stub):
        assert "@tag.setter" in _block(stub, "class Widget")

    def test_class_constant(self, stub):
        assert "LIMIT: ClassVar[int]" in stub

    def test_nested_class(self, stub):
        widget = _block(stub, "class Widget")
        assert "    class Kind:" in widget and "        def clear(self) -> None: ..." in widget

    def test_method_without_signature(self, stub):
        assert "def mystery(self, *args: Any, **kwargs: Any) -> Any: ..." in stub

    def test_class_docstring(self):
        text, _ = _render(include_docstrings=True)
        assert 'class Widget:\n    """A widget."""' in text
        assert '"""Width in pixels."""' in text


class TestEnums:
    def test_pybind_enum_members_and_accessors(self, stub):
        mode = _block(stub, "class Mode")
        assert "FAST: ClassVar[Mode]" in mode and "SLOW: ClassVar[Mode]" in mode
        assert "def __init__(self, value: SupportsInt) -> None: ..." in mode
        assert "def name(self) -> str: ..." in mode and "def value(self) -> int: ..." in mode

    def test_real_enum(self, stub):
        assert "class Cap(Enum):\n    BUTT = 0\n    ROUND = 1" in stub
        assert "from enum import Enum" in stub

    def test_exported_member_is_typed_by_its_class(self, stub):
        assert "FAST: Mode" in stub


class TestValues:
    def test_constants(self, stub):
        assert "COUNT: int" in stub
        assert "NAMES: tuple[str, ...]" in stub


def test_probe_finds_read_only_getset():
    from stubpy.compiled.introspect._values import is_writable

    descriptor = int.__dict__.get("real")
    if not isinstance(descriptor, types.GetSetDescriptorType):
        pytest.skip("int.real is not a getset descriptor on this interpreter")
    assert is_writable(int, descriptor) is False
    assert is_writable(Widget, Widget.__dict__["tag"]) is True


class TestEnumDefaults:
    def test_member_of_local_enum(self, stub):
        assert "mode: Mode = Mode.FAST" in _block(stub, "class Widget")

    def test_enum_of_another_module_is_qualified_and_imported(self):
        from .fakes import FakeBuiltin

        pick = FakeBuiltin("pick", "pick(c: other.Color = <Color.RED: 0>) -> None\n")
        text, _ = _render(fake_module(pick=pick))
        assert "def pick(c: other.Color = other.Color.RED) -> None: ..." in text and "import other\n" in text


def test_enum_defaults_resolve_without_the_annotation_naming_the_enum():
    from .fakes import FakeBuiltin

    pick = FakeBuiltin("pick", "pick(m: int = <Mode.FAST: 0>, c: object = <Cap.ROUND: 1>, z = <Nope.X: 2>) -> None\n")
    text, _ = _render(fake_module(pick=pick))
    assert "m: int = Mode.FAST" in text and "c: object = Cap.ROUND" in text and "z=..." in text


def test_callable_objects_named_after_the_parent_are_values_and_imported_ones_are_skipped():
    class Universal:
        """A numpy-style ufunc: a callable object whose ``__module__`` names the public parent package."""

        def __call__(self, *args):
            return args

    ufunc, imported = Universal(), Universal()
    Universal.__module__ = "collections"
    ext = types.ModuleType("collections._fake")
    ext.add = ufunc
    assert isinstance(build_compiled_table(ext).table.get("add"), VariableSymbol)
    sibling = types.ModuleType("other._fake")
    sibling.helper = imported  # a Cython function imported from a sibling module: still skipped
    assert "helper" not in build_compiled_table(sibling).table



@pytest.mark.skipif(collections.OrderedDict.__module__ != "collections" or collections.OrderedDict.__flags__ & (1 << 9),
                    reason="needs OrderedDict to be a C type claiming the collections package")
def test_c_types_named_after_the_parent_package_are_defined_in_the_extension():

    class Local:
        """A Python class claiming the parent: Python classes are defined where their source is."""

    Local.__module__ = "collections"
    ext = types.ModuleType("collections._fake")
    ext.OrderedDict = collections.OrderedDict  # a C type whose __module__ is the pure-Python parent
    ext.Local = Local
    built = build_compiled_table(ext).table
    assert isinstance(built.get("OrderedDict"), ClassSymbol) and "Local" not in built
    unrelated = types.ModuleType("other._fake")
    unrelated.OrderedDict = collections.OrderedDict
    assert not isinstance(build_compiled_table(unrelated).table.get("OrderedDict"), ClassSymbol)


def test_runtime_generic_c_types_are_variadic_generic():
    from stubpy.compiled.introspect._classes import _runtime_generic

    class Python(list):
        """A Python subclass: inherits subscripting, so declares nothing new."""

    assert _runtime_generic(list) and not _runtime_generic(Python) and not _runtime_generic(int)


@pytest.mark.skipif(collections.OrderedDict.__module__ != "collections" or collections.OrderedDict.__flags__ & (1 << 9)
                    or "__class_getitem__" not in vars(collections.OrderedDict),
                    reason="needs OrderedDict to be a subscriptable C type claiming the collections package")
def test_variadic_generic_class_declares_its_type_var_tuple():
    ext = types.ModuleType("collections._fake")
    ext.OrderedDict = collections.OrderedDict
    text, _ = _render(ext)
    assert "_Ts = TypeVarTuple('_Ts')" in text and "class OrderedDict(Generic[Unpack[_Ts]]" in text


def test_subclass_of_a_stdlib_generic_is_not_made_generic():
    """pyarrow's ``class InvalidRow(_InvalidRow)`` over a ``namedtuple``: ``tuple`` is subscriptable at run time,
    but a stub's named tuple is not generic, so ``_InvalidRow[Unpack[_Ts]]`` failed (``valid-type``)."""
    ext = types.ModuleType("fakeext")
    row = collections.namedtuple("_Row", "expected actual")
    row.__module__ = "fakeext"

    class Row(row):
        pass

    Row.__module__ = "fakeext"
    ext._Row, ext.Row = row, Row
    text, _ = _render(ext)
    assert "class Row(_Row): ..." in text and "Unpack" not in text


def test_classes_a_module_only_imported_are_imported_from_their_public_home():
    from .fakes import FakeBuiltin

    sizes = FakeBuiltin("sizes", "sizes(counts: Counter) -> int\n")
    text, _ = _render(fake_module(sizes=sizes, Counter=collections.Counter))
    assert "def sizes(counts: Counter) -> int" in text and "from collections import Counter" in text


def test_module_metadata_dunders_of_a_compiled_module_are_declared():
    text, _ = _render(fake_module(__version__="2.1.0", __doc_extra__="x"))
    assert "__version__: str" in text and "__doc_extra__" not in text


def test_names_a_python_home_imports_back_are_defined_in_the_extension(tmp_path, monkeypatch):
    import sys

    home_file = tmp_path / "errs.py"
    home_file.write_text("from collections._fake import OrderedDict\n")
    home = types.ModuleType("errs")
    home.__file__ = str(home_file)
    monkeypatch.setitem(sys.modules, "errs", home)

    class Claimed:
        """A compiled class claiming the Python module that only imports it back."""

    Claimed.__module__ = "errs"
    Claimed.__name__ = Claimed.__qualname__ = "OrderedDict"
    ext = types.ModuleType("collections._fake")
    ext.OrderedDict = Claimed
    assert isinstance(build_compiled_table(ext).table.get("OrderedDict"), ClassSymbol)


def test_bases_claiming_a_module_that_does_not_hold_them():
    ext = types.ModuleType("collections._fake")
    ext._Stats = collections.namedtuple("Stats", "hits misses", module="_frozen_importlib")
    ext.Stats = type("Stats", (ext._Stats,), {"__module__": ext.__name__, "__slots__": ()})
    ext.Info = collections.namedtuple("Info", "major", module="_frozen_importlib")
    ext._Base = type("Base", (), {"__module__": "_frozen_importlib", "close": lambda self: None})
    ext.Ledger = type("Ledger", (ext._Base,), {"__module__": ext.__name__})
    text, _ = _render(ext)
    assert "_frozen_importlib" not in text
    assert "class Stats(NamedTuple):\n    hits: Any\n    misses: Any" in text
    assert "class Info(NamedTuple):\n    major: Any\n" in text
    assert "class Ledger:\n    def close(self)" in text


def test_disabled_hash_of_a_compiled_class_is_ignored():
    ext = types.ModuleType("collections._fake")
    ext.Keyed = type("Keyed", (), {"__module__": ext.__name__, "__eq__": lambda self, other: True})
    assert "__hash__: ClassVar[None]  # type: ignore[assignment]" in _render(ext)[0]


@pytest.mark.parametrize(("value", "expected"), [
    ((1, 2), "tuple[int, ...]"), ((0, "rgb"), "tuple"), ([1, None], "list"), ({1, "a"}, "set"),
    ({"a": 1}, "dict[str, int]"), ({"a": 1, 2: "b"}, "dict"),
])
def test_containers_with_unknown_items_stay_bare(value, expected):
    assert value_type(value, TypeMapper("m"), {}) == expected


def test_a_builtin_class_bound_under_another_name_is_an_alias():
    """pyarrow.lib's ``ArrowIOError = IOError``; C modules' ``error = OSError`` (``select``, ``socket``)."""
    module = fake_module(ArrowIOError=OSError, error=OSError, ValueError=ValueError, _Private=KeyError)
    text, _ = _render(module)
    assert "\nArrowIOError = OSError\n" in text and "\nerror = OSError\n" in text
    assert "ValueError =" not in text and "_Private" not in text
    assert "import builtins" not in text
