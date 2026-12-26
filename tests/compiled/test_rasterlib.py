"""Stubs for ``corpora/rasterlib``: real C API, Cython, pybind11 and nanobind modules (built for one interpreter)."""
from __future__ import annotations

import ast
import importlib
import shutil
import sys
from pathlib import Path

import pytest

import stubpy
from stubpy.cli import main
from tests.conftest import one_line

CORPUS = Path(__file__).resolve().parents[2] / "corpora" / "rasterlib"
PACKAGE = CORPUS / "rasterlib"
EXTENSIONS = ("_scanline", "_pattern", "_filters", "_composite", "_codec")
FILTERS = "_filters/__init__.pyi"  # a stub package: ``_filters`` builds the submodule ``errors``


def _importable() -> bool:
    """True when ``rasterlib._filters`` imports from the corpus folder on this interpreter."""
    if not PACKAGE.is_dir():
        return False
    sys.path.insert(0, str(CORPUS))
    try:
        importlib.import_module("rasterlib._filters")
        return True
    except Exception:
        return False
    finally:
        sys.path.remove(str(CORPUS))


pytestmark = pytest.mark.skipif(not _importable(), reason="rasterlib's extensions are not built for this interpreter")


@pytest.fixture(scope="module")
def stubs(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("rasterlib-stubs")
    report = stubpy.generate(PACKAGE, out)
    assert report.ok, report.summary()
    return out / "rasterlib"


def _read(stubs: Path, rel: str) -> str:
    return (stubs / rel).read_text(encoding="utf-8")


def _stub(name: str) -> str:
    return FILTERS if name == "_filters" else f"{name}.pyi"


def _block(text: str, header: str) -> str:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header))
    end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i][0].isspace()
                and not lines[i].startswith(")")), len(lines))
    return "\n".join(lines[start:end])


def test_every_extension_is_stubbed_and_every_stub_parses(stubs):
    for name in EXTENSIONS:
        assert (stubs / _stub(name)).is_file(), name
    parsed = list(stubs.rglob("*.pyi"))
    assert len(parsed) > 10
    for stub in parsed:
        ast.parse(stub.read_text(encoding="utf-8"), filename=str(stub))


def test_check_matches_generate(stubs):
    assert stubpy.check(PACKAGE, stubs.parent).ok


def test_pybind11_overloads(stubs):
    text = _read(stubs, FILTERS)
    for name in ("gaussian_blur", "flood"):
        assert text.count(f"def {name}(") == 2
        assert f"@overload\ndef {name}(" in text


def test_pybind11_enum(stubs):
    blend = _block(_read(stubs, FILTERS), "class BlendMode")
    assert "NORMAL: ClassVar[BlendMode]" in blend and "LIGHTEN: ClassVar[BlendMode]" in blend
    assert "def value(self) -> int: ..." in blend


def test_nanobind_enum(stubs):
    text = _read(stubs, "_composite.pyi")
    assert "class LineJoin(Enum):\n    MITER = 0" in text


def test_read_only_and_writable_properties(stubs):
    light = _block(_read(stubs, FILTERS), "class LightSource")
    assert "def kind(self) -> LightType: ..." in light and "@kind.setter" not in light
    assert "@position.setter" in light
    rasterizer = _block(_read(stubs, "_scanline.pyi"), "class Rasterizer")
    assert "@width.setter" not in rasterizer and "@height.setter" not in rasterizer
    assert "@samples.setter" in rasterizer


def test_constructor_overloads(stubs):
    transfer = _block(_read(stubs, FILTERS), "class TransferFunction")
    assert transfer.count("def __init__(") == 4


def test_no_extension_falls_back_to_generic_arguments(stubs):
    for name in EXTENSIONS:
        assert "*args: Any" not in _read(stubs, _stub(name)), name
    text = _read(stubs, "_geometry.pyi")
    for header in ("class Shape:", "class Polyline(", "class Polygon(", "class Square(", "class _Handle:", "def unit_square("):
        text = text.replace(_block(text, header), "")
    assert "*args: Any" not in text


def test_text_signatures_keep_positional_only(stubs):
    text = _read(stubs, "_scanline.pyi")
    assert "def polygon_area(points, /) -> float: ..." in text
    assert "rule=0, samples=4, /) -> None: ..." in one_line(_block(text, "def fill_polygons("))


def test_text_signature_defaults_typed_under_default_inference_all(tmp_path):
    extension = next(p for p in PACKAGE.glob("_scanline.*") if p.suffix in (".pyd", ".so"))
    report = stubpy.generate(extension, tmp_path, config=stubpy.Config(default_inference="all"))
    assert report.ok, report.summary()
    text = next(tmp_path.rglob("_scanline.pyi")).read_text(encoding="utf-8")
    assert "rule: int = 0, samples: int = 4, /) -> None: ..." in one_line(_block(text, "def fill_polygons("))


def test_cython_c_types(stubs):
    text = _read(stubs, "_codec.pyi")
    unfilter = _block(text, "def unfilter(")
    assert "raw: Buffer," in unfilter and "height: int," in unfilter and "bpp: int," in unfilter
    ycc = _block(text, "def ycbcr_to_rgb(")
    assert "y: Buffer," in ycc and "cr: Buffer," in ycc
    pattern = _read(stubs, "_pattern.pyi")
    assert "class PatternTile:" in pattern and "def pattern_fill(" in pattern


def test_nanobind_keyword_only(stubs):
    over = _block(_read(stubs, "_composite.pyi"), "def over(")
    assert "*,\n    opacity: float = 1.0," in over
    assert "dst: numpy.typing.NDArray[numpy.float32]" in over


def test_subclass_inherits_compiled_constructor(stubs):
    text = _read(stubs, "raster/rasterizer.pyi")
    rasterizer = _block(text, "class Rasterizer(")
    assert rasterizer.startswith("class Rasterizer(_scanline.Rasterizer):")
    assert "width: int" in rasterizer and 'rule: str = "nonzero"' in rasterizer and "samples: int = 4" in rasterizer
    assert "**kwargs" not in rasterizer
    table = _block(_read(stubs, "raster/tables.pyi"), "class HuffmanTable(")
    assert table.startswith("class HuffmanTable(_codec.HuffmanTable):")
    init = table.split("def uniform")[0]
    assert "counts," in init and "table_class: Any = ..." in init and "**kwargs" not in table


def test_function_kwargs_resolved(stubs):
    blur = _block(_read(stubs, "filters/__init__.pyi"), "def blur(")
    assert "sy: float | None = None" in blur and "**kwargs" not in blur


def test_numba_functions_are_plain_defs(stubs):
    text = _read(stubs, "_jit.pyi")
    assert "def downscale(" in text and "use_jit: bool = True" in text and "Dispatcher" not in text


def test_docsync_round_trip(stubs, tmp_path, capsys):
    stub = tmp_path / "_filters.pyi"
    shutil.copy(stubs / FILTERS, stub)
    original = stub.read_text(encoding="utf-8")
    sys.path.insert(0, str(CORPUS))
    try:
        assert main(["docstrings", "check", str(stub), "-m", "rasterlib._filters"]) == 1
        result = stubpy.sync_docstrings(stub, "rasterlib._filters")
        assert "gaussian_kernel" in result.updated and "LightSource" in result.updated
        assert not stubpy.sync_docstrings(stub, "rasterlib._filters").changed
        assert main(["docstrings", "check", str(stub), "-m", "rasterlib._filters"]) == 0
    finally:
        sys.path.remove(str(CORPUS))
    synced = stub.read_text(encoding="utf-8")
    assert '"""Normalized 1-D Gaussian weights."""' in synced
    assert _without_docstrings(synced) == _without_docstrings(original)


def _without_docstrings(text: str) -> str:
    """The AST dump of *text* with every docstring replaced by ``...``."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(
                getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Expr(ast.Constant(...))]
    return ast.dump(tree)


def test_cli_module_option_and_dotted_target(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(CORPUS)
    assert main(["generate", "-m", "rasterlib._composite", "-o", str(tmp_path / "a")]) == 0
    assert "def over(" in (tmp_path / "a" / "rasterlib" / "_composite.pyi").read_text(encoding="utf-8")
    assert main(["generate", "rasterlib._scanline", "-o", str(tmp_path / "b")]) == 0
    assert (tmp_path / "b" / "rasterlib" / "_scanline.pyi").is_file()
    capsys.readouterr()
    assert main(["render", "rasterlib._filters"]) == 0
    assert "class LightSource:" in capsys.readouterr().out


def test_render_extension_file_path():
    path = next(PACKAGE.glob("_pattern.*.pyd"), None) or next(PACKAGE.glob("_pattern.*.so"))
    result = stubpy.render(path)
    assert result.ok and result.module_name == "rasterlib._pattern"
    assert "class PatternTile:" in result.text


def test_subclass_forwarding_unchanged_copies_pybind11_overloads(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(CORPUS))
    src = tmp_path / "transfer_sub.py"
    src.write_text(
        "from rasterlib._filters import TransferFunction, TransferType\n\n"
        "class Transfer(TransferFunction):\n"
        "    def __init__(self, *args, **kwargs):\n"
        "        super().__init__(*args, **kwargs)\n",
        encoding="utf-8",
    )
    text = stubpy.render(src).text
    ast.parse(text)
    block = _block(text, "class Transfer(")
    assert block.count("@overload") == 4
    assert "def __init__(self) -> None: ..." in block
    assert "kind: TransferType," in block
    assert "values: Sequence[SupportsFloat | SupportsIndex]" in block
    assert "intercept: SupportsFloat | SupportsIndex = 0.0" in block
    assert "*args" not in block


def test_c_api_module_functions_and_constants(stubs):
    text = _read(stubs, "_scanline.pyi")
    assert "def polygon_area(points, /) -> float: ..." in text
    assert "def version(" in text
    assert "NONZERO: int" in text and "EVENODD: int" in text and "HAVE_OPENMP: bool" in text


def test_compiled_types_follow_the_python_rule(stubs):
    text = _read(stubs, "_scanline.pyi")
    if "def blend_rows(" not in text:
        pytest.skip("rasterlib._scanline predates blend_rows on this interpreter")
    assert "def blend_rows(rows, order: tuple, fill=None) -> object: ..." in text
    assert "def fill(self, polygons, rule: int = 0) -> None: ..." in text
    assert "DEFAULT_ORDER: tuple\n" in text
    assert "max_length(self): ..." in _read(stubs, "_codec.pyi")
    assert "Any" not in text


def test_cython_cpdef_enums(stubs):
    text = _read(stubs, "_codec.pyi")
    assert "from enum import IntEnum" in text
    assert "class PngFilter(IntEnum):\n    NONE = 0\n    SUB = 1\n    UP = 2\n    AVERAGE = 3\n    PAETH = 4" in text
    assert "class TableClass(IntEnum):\n    DC = 0\n    AC = 1" in text


def test_cython_cdef_class_and_exception(stubs):
    text = _read(stubs, "_codec.pyi")
    table = _block(text, "class HuffmanTable")
    assert "table_class: TableClass = TableClass.DC" in table and "-> None: ..." in table
    assert "def packed(self) -> numpy.typing.NDArray[numpy.int32]: ..." in table
    assert "def max_length(self)" in table and "@max_length.setter" not in table
    assert "@counts.setter" in table and "@values.setter" in table and "@table_class.setter" not in table
    assert "class CodecError(ValueError):" in text
    unfilter = _block(text, "def unfilter(")
    assert "raw: Buffer," in unfilter and "bpp: int," in unfilter
    assert "def ycbcr_to_rgb(" in text


def test_pybind11_resample_keyword_only_and_enum(stubs):
    text = _read(stubs, FILTERS)
    resample = _block(text, "def resample(")
    assert "height: SupportsInt | SupportsIndex,\n    width: SupportsInt | SupportsIndex,\n    *,\n" in resample
    assert "filter: ResampleFilter = ResampleFilter.BILINEAR," in resample
    enum = _block(text, "class ResampleFilter")
    assert "NEAREST: ClassVar[ResampleFilter]" in enum and "BILINEAR: ClassVar[ResampleFilter]" in enum
    assert "def name(self) -> str: ..." in enum and "def value(self) -> int: ..." in enum


def test_nanobind_frame_packer_and_pixel_format(stubs):
    text = _read(stubs, "_composite.pyi")
    assert "class PixelFormat(Enum):\n    RGBA = 0\n    RGB = 1\n    BGRA = 2" in text
    packer = _block(text, "class FramePacker")
    assert "    *,\n        format: PixelFormat = PixelFormat.RGBA," in packer
    assert "background: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)," in packer
    for prop in ("width", "height", "frames", "frame_bytes"):
        assert f"def {prop}(self) -> int: ..." in packer and f"@{prop}.setter" not in packer
    assert "@format.setter" in packer and "@background.setter" in packer
    assert "def pack(self, img: numpy.typing.NDArray[numpy.float32]) -> bytes: ..." in packer


def test_compiled_stubs_parse_on_their_own(stubs):
    for name in EXTENSIONS:
        assert ast.parse(_read(stubs, _stub(name))).body, name



def test_c_api_signatures_from_the_c_source(stubs):
    if not (stubs / "_geometry.pyi").is_file():
        pytest.skip("rasterlib._geometry is not built for this interpreter")
    text = _read(stubs, "_geometry.pyi")
    assert "def distance(a: Point, b: Point, /) -> float: ..." in one_line(text)
    assert "*, strict: bool = ...) -> float: ..." in one_line(_block(text, "def clamp("))
    assert "def quadrant(point, /) -> int: ..." in text
    assert "def greet(name: str | None, /) -> str | None: ..." in text
    assert "def origin_count() -> int: ..." in text
    point = _block(text, "class Point")
    assert "def __init__(self, x: float = ..., y: float = ...) -> None: ..." in point
    assert "def scale(self, factor: float, /) -> None: ..." in point
    assert "def translate(self, dx: float, dy: float = ...) -> None: ..." in point
    assert "def as_tuple(self) -> tuple[float, float]: ..." in point
    assert "def x(self, value: float) -> None: ..." in point
    assert "def id(self) -> int: ..." in point and "@id.setter" not in point
    assert "def norm(self) -> float: ..." in point and "def label(self, value: str) -> None: ..." in point
    assert "*args" not in point and "*args" not in _block(text, "def distance(")


def test_pybind11_dtype_overloads_merge(stubs):
    text = _read(stubs, FILTERS)
    assert text.count("def mean(") == 1
    assert "\ndef mean(a: numpy.typing.ArrayLike) -> float | int: ..." in text


def test_c_names_claimed_by_the_parent_package(stubs):
    if not (stubs / "_geometry.pyi").is_file():
        pytest.skip("rasterlib._geometry is not built for this interpreter")
    text = _read(stubs, "_geometry.pyi")
    assert "def sides(self) -> int: ..." in _block(text, "class Shape:")
    assert "\ndef unit_square(" in text
    init = _read(stubs, "__init__.pyi")
    assert "from ._geometry import Shape as Shape, unit_square as unit_square" in init
    assert "class Shape" not in init and "def unit_square" not in init


def test_c_type_with_class_getitem_is_generic(stubs):
    if not (stubs / "_geometry.pyi").is_file():
        pytest.skip("rasterlib._geometry is not built for this interpreter")
    text = _read(stubs, "_geometry.pyi")
    assert '_Ts = TypeVarTuple("_Ts")' in text
    assert "class Polyline(Generic[Unpack[_Ts]]):" in text
    polyline = text[text.index("class Polyline"):]
    polyline = polyline[:polyline.find("\nclass ") % (len(polyline) + 1)]
    assert "__class_getitem__" not in polyline  # Generic already makes it subscriptable


def test_c_subtypes_of_a_runtime_generic_type_pass_its_parameters_on(stubs):
    """``Polygon(Polyline)`` and ``Square(Polygon)`` are subscriptable through the ``__class_getitem__`` they
    inherit, but were written ``class Polygon(Polyline)``: not generic, so ``Polygon[int]`` failed to type check
    (numpy's ``np.floating[_64Bit]``)."""
    if not (stubs / "_geometry.pyi").is_file():
        pytest.skip("rasterlib._geometry is not built for this interpreter")
    text = _read(stubs, "_geometry.pyi")
    assert "class Polygon(Polyline[Unpack[_Ts]]):" in text, text
    assert "class Square(Polygon[Unpack[_Ts]]):" in text, text


def test_python_subclass_of_a_named_tuple_stays_plain(stubs):
    if not (stubs / "_codec.pyi").is_file():
        pytest.skip("rasterlib._codec is not built for this interpreter")
    text = _read(stubs, "_codec.pyi")
    marker = text[text.index("class Marker("):]
    assert marker.startswith(("class Marker(_Marker):", "class Marker(NamedTuple):")), marker[:80]
    assert "Unpack" not in marker.split("\nclass ")[0]


def test_function_made_from_a_lone_method_def_keeps_its_parameters(stubs):
    if not (stubs / "_geometry.pyi").is_file():
        pytest.skip("rasterlib._geometry is not built for this interpreter")
    text = _read(stubs, "_geometry.pyi")
    assert "def unit_square() -> Shape:" in text  # its own PyMethodDef; returns PyObject_New(.., &ShapeType)


def test_module_that_installs_a_compiled_module_in_its_place_is_stubbed_as_that_module(stubs):
    shim = (stubs / "geometry_shim.pyi").read_text(encoding="utf-8")
    native = (stubs / "_geometry.pyi").read_text(encoding="utf-8")
    assert "class Point" in shim and "def distance(" in shim and "import sys" not in shim
    native = native.replace(_block(native, "class _Handle:") + "\n", "")  # kept only where handles.py imports it
    assert shim.split("class Point")[1] == native.split("class Point")[1]


def test_source_only_c_functions_read_their_pydoc_strvar_docstrings(stubs, tmp_path):
    report = stubpy.generate(PACKAGE, tmp_path, config=stubpy.Config(imports="none"))
    assert report.ok, report.summary()
    source_only = next(tmp_path.rglob("_scanline.pyi")).read_text(encoding="utf-8").splitlines()
    imported = _read(stubs, "_scanline.pyi").splitlines()
    for name in ("fill_polygons", "polygon_area", "version"):
        line = next(x for x in imported if x.startswith(f"def {name}("))
        assert line in source_only
    assert "def blend_rows(rows, order: tuple, fill=None) -> object: ..." in source_only


def test_a_compiled_package_holding_its_own_file_submodule_stubs_it_once(stubs):
    if not list((PACKAGE / "kernels").glob("__init__.*.pyd")) + list((PACKAGE / "kernels").glob("__init__.*.so")):
        pytest.skip("kernels/__init__ is not compiled on this interpreter")
    kernels = stubs / "kernels"
    assert sorted(p.relative_to(kernels).as_posix() for p in kernels.rglob("*.pyi")) == ["__init__.pyi", "box.pyi"]
    assert "from . import box as box" in _read(stubs, "kernels/__init__.pyi")
    assert "def width(size: int) -> int: ..." in _read(stubs, "kernels/box.pyi")


def test_pyx_hook_methods_with_only_a_docstring_or_raise_are_left_untyped(stubs):
    block = _block(_read(stubs, "_pattern.pyi"), "class PatternTile")
    assert "    def on_fill(self, out): ..." in block
    assert "    def tile_key(self): ..." in block


def test_a_display_protocol_method_is_kept_as_public(stubs):
    block = _block(_read(stubs, "_pattern.pyi"), "class PatternTile")
    assert "    def _repr_png_(self) -> builtins.bytes: ..." in block and "_scratch" not in block


def test_a_base_this_module_defines_is_written_by_its_own_name(stubs):
    codec = _read(stubs, "_codec.pyi")  # ``CodecWarning.__module__`` names the module that re-exports it
    assert "class TruncatedWarning(CodecWarning): ..." in codec and "codec_warnings" not in codec


def test_an_alias_through_a_submodule_with_no_file_keeps_its_chain(stubs):
    text = _read(stubs, "filter_errors.pyi")  # ``errors`` is built by ``_filters``, as pyo3 builds its submodules
    assert "_Reason: TypeAlias = filter_errors._Reason" in text, text
    assert "from rasterlib._filters import errors as filter_errors" in text


def test_a_submodule_with_no_file_makes_its_extension_a_stub_package(stubs):
    assert not (stubs / "_filters.pyi").exists()
    assert "from . import errors as errors" in _read(stubs, FILTERS)
    reason = _block(_read(stubs, "_filters/errors.pyi"), "class _Reason")
    assert "UNSUPPORTED" in reason and "BACKEND" in reason, reason


def test_a_chain_through_an_extension_bound_under_another_name_is_respelled(stubs, tmp_path):
    imported = _read(stubs, "scan_jobs.pyi")
    assert "scan_core.core" not in imported and "Rasterizer | None" in imported, imported
    stubpy.generate(PACKAGE, tmp_path, config=stubpy.Config(imports="none"))
    source_only = next(tmp_path.rglob("scan_jobs.pyi")).read_text(encoding="utf-8")
    assert "from rasterlib import _scanline" in source_only and "-> _scanline.Rasterizer | None" in source_only


def test_builtin_classes_bound_under_other_names_are_aliases(stubs):
    assert "\nerror = OSError\n" in _read(stubs, "_geometry.pyi")  # PyModule_AddObjectRef(m, "error", PyExc_OSError)
    assert "\nCodecIOError = OSError\n" in _read(stubs, "_codec.pyi")  # CodecIOError = IOError in the .pyx


def test_alias_of_a_class_whose_tp_name_leaves_out_the_package(stubs):
    """``GeometryHandle = _geo._Handle``, ``tp_name`` ``"_geometry._Handle"`` (numba's ``MemInfo``): the stub
    imported from ``_geometry``, which nothing imports, and ``_geometry.pyi`` left the private class out."""
    assert "from ._geometry import _Handle\n" in _read(stubs, "handles.pyi")
    assert "class _Handle:" in _read(stubs, "_geometry.pyi")
