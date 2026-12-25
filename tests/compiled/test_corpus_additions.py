"""Real-corpus cases in ``corpora/rasterlib``: third-party wrappers, a broken parent, multi-platform builds."""
from __future__ import annotations

import importlib.machinery
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import stubpy

PACKAGE = Path(__file__).resolve().parents[2] / "corpora" / "rasterlib" / "rasterlib"
OTHER_PLATFORMS = (
    ".cp38-win32.pyd",
    ".cp39-win_arm64.pyd",
    ".cpython-39-x86_64-linux-gnu.so",
    ".cpython-310-aarch64-linux-gnu.so",
    ".cpython-313-darwin.so",
    ".abi3.so",
    ".pypy39-pp73-x86_64-linux-gnu.so",
)


def _imports() -> bool:
    """True when ``rasterlib.raster`` imports from the corpus folder, which needs every extension built.

    Probed in a child process: an extension dropped from ``sys.modules`` cannot be imported again (the C++
    ``_composite`` aborts the process), so this one must not import the corpus before the tests do.
    """
    built = any((PACKAGE / f"_composite{s}").is_file() for s in importlib.machinery.EXTENSION_SUFFIXES)
    if not built or sys.platform == "emscripten":  # nothing built for this interpreter, or no processes
        return False
    probe = "import sys; sys.path.insert(0, sys.argv[1]); import rasterlib.raster.levels"
    try:
        result = subprocess.run([sys.executable, "-c", probe, str(PACKAGE.parent)], capture_output=True)
    except OSError:
        return False
    return result.returncode == 0


IMPORTS = _imports()


def _built(stem: str) -> Path | None:
    return next((PACKAGE / f"{stem}{s}" for s in importlib.machinery.EXTENSION_SUFFIXES
                 if (PACKAGE / f"{stem}{s}").is_file()), None)


@pytest.fixture(scope="module")
def stubs(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("rasterlib-additions")
    stubpy.generate(PACKAGE, out)
    return out / "rasterlib"


def _def(text: str, name: str) -> str:
    start = text.index(f"def {name}(")
    return text[start:min(i for i in (text.find(": ...", start), text.find(":\n", start)) if i != -1)]  # a body or a docstring


def _levels(stubs: Path, name: str) -> str:
    return _def((stubs / "raster" / "levels.pyi").read_text(encoding="utf-8"), name)


@pytest.mark.skipif(not IMPORTS, reason="rasterlib does not import on this interpreter")
def test_numpy_clip_wrapper_expands_to_the_third_party_signature(stubs):
    clamp = _levels(stubs, "clamp")
    assert "coverage: np.ndarray" in clamp and "lo: float = 0.0" in clamp and "hi: float = 1.0" in clamp
    assert "out=None" in clamp and "min=..." in clamp and "max=..." in clamp
    assert clamp.count("**kwargs") == 1


@pytest.mark.skipif(not IMPORTS, reason="rasterlib does not import on this interpreter")
def test_numpy_asarray_wrapper_expands_from_a_builtin_signature(stubs):
    as_coverage = _levels(stubs, "as_coverage")
    for part in ("values,", "*,", "dtype=None", 'order: Literal["C", "F", "A", "K"] | None = None', "copy: bool | None = None", "like=None"):
        assert part in as_coverage
    assert "**kwargs" not in as_coverage


@pytest.mark.skipif(not IMPORTS, reason="rasterlib does not import on this interpreter")
def test_ufunc_wrapper_expands_from_a_ufunc(stubs):
    scale = _levels(stubs, "scale")
    assert "factor: float" in scale and "where: bool = True" in scale and 'casting: str = "same_kind"' in scale
    assert "**kwargs" not in scale


@pytest.mark.skipif(IMPORTS, reason="rasterlib imports, so the wrappers expand")
def test_wrappers_keep_kwargs_when_the_package_cannot_import(stubs):
    assert "**kwargs" in _levels(stubs, "clamp")
    assert "def as_coverage(values, **kwargs) -> np.ndarray" in _levels(stubs, "as_coverage")
    assert "**kwargs" in _levels(stubs, "scale")


@pytest.fixture(scope="module")
def plugins_report(tmp_path_factory):
    out = tmp_path_factory.mktemp("rasterlib-plugins")
    return stubpy.generate(PACKAGE / "plugins", out), out


def test_broken_parent_package_falls_back_to_source(plugins_report):
    report, out = plugins_report
    assert report.ok
    by_name = {r.source.name: r for r in report}
    init = by_name["__init__.py"]
    assert any("No module named 'rasterlib_gpu'" in d.message for d in init.warnings)
    assert "DEVICE: Incomplete" in init.text
    gamma = by_name["gamma.py"]
    assert gamma.ok
    assert any("rasterlib.plugins failed to import" in d.message for d in gamma.warnings)
    assert "def gamma_table(gamma: float = ..., size: int = 256) -> np.ndarray: ..." in gamma.text
    assert "DEFAULT_GAMMA: float" in gamma.text and "class GammaCurve:" in gamma.text


def test_broken_parent_does_not_leak_into_sys_modules(plugins_report):
    assert "rasterlib.plugins" not in sys.modules


def test_broken_parent_stubs_alongside_a_native_sibling(tmp_path):
    built = _built("_geometry")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    folder = tmp_path / "rasterlib" / "plugins"
    shutil.copytree(PACKAGE / "plugins", folder)
    shutil.copy(built, folder / built.name)
    report = stubpy.generate(folder, tmp_path / "out")
    assert report.ok
    native = next(r for r in report if r.source.name == built.name)
    assert native.ok and native.text
    assert any(r.source.name == "gamma.py" and r.text for r in report)


@pytest.fixture
def pattern_package(tmp_path):
    """An empty ``rasterlib`` package holding the built ``_pattern``, with the corpus's ``rasterlib`` set aside."""
    built = _built("_pattern")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    pkg = tmp_path / "rasterlib"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    shutil.copy(built, pkg / built.name)
    saved = {n: m for n, m in sys.modules.items() if n == "rasterlib" or n.startswith("rasterlib.")}
    for name in saved:
        del sys.modules[name]
    yield pkg, built
    for name in [n for n in sys.modules if n == "rasterlib" or n.startswith("rasterlib.")]:
        del sys.modules[name]
    sys.modules.update(saved)


@pytest.fixture
def multi_platform(pattern_package):
    pkg, built = pattern_package
    shutil.copy(PACKAGE / "_pattern.pyx", pkg / "_pattern.pyx")
    fakes = []
    for suffix in OTHER_PLATFORMS:
        if suffix not in importlib.machinery.EXTENSION_SUFFIXES:
            fake = pkg / f"_pattern{suffix}"
            fake.write_bytes(b"not a real extension")
            fakes.append(fake)
    return pkg, built, fakes


def test_picks_the_build_for_the_running_interpreter(multi_platform, tmp_path):
    pkg, built, fakes = multi_platform
    assert fakes
    report = stubpy.generate(pkg, tmp_path / "out")
    assert report.ok, report.summary()
    sources = [r.source.name for r in report]
    assert sources.count(built.name) == 1
    assert not any(f.name in sources for f in fakes)
    assert len([n for n in sources if n.startswith("_pattern")]) == 1
    assert [p.name for p in (tmp_path / "out" / "rasterlib").glob("_pattern*")] == ["_pattern.pyi"]


def test_pyx_still_supplies_the_cython_types(multi_platform, tmp_path):
    pkg, built, _ = multi_platform
    text = stubpy.render(pkg / built.name).text
    assert "def pattern_fill(" in text and "bilinear: bool = True" in text
    assert "out: Buffer" in text and "def set_num_threads(n: int) -> None: ..." in text


@pytest.mark.skipif(not IMPORTS, reason="rasterlib's extensions are not built")
def test_two_runs_in_one_process_keep_the_extension_modules_loaded(tmp_path):
    """A C++ extension imported again after leaving ``sys.modules`` aborts the process; the loader keeps them."""
    for n in range(2):
        report = stubpy.generate(PACKAGE, tmp_path / str(n))
        assert report.ok, report.summary()
    assert "rasterlib._composite" in sys.modules
    assert (tmp_path / "0" / "rasterlib" / "_composite.pyi").read_text() == (
        tmp_path / "1" / "rasterlib" / "_composite.pyi").read_text()


def _tile_members(text: str) -> str:
    return text[text.index("class PatternTile"):]


def test_pyx_source_class_member_named_like_a_builtin_qualifies_the_builtin(tmp_path):
    pkg = tmp_path / "rasterlib"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    shutil.copy(PACKAGE / "_pattern.pyx", pkg / "_pattern.pyx")
    text = stubpy.render(pkg / "_pattern.pyx").text
    tile = _tile_members(text)
    assert "def bytes(self) -> builtins.bytes: ..." in tile and "def raw(self) -> builtins.bytes: ..." in tile
    assert "import builtins" in text


def test_built_class_member_named_like_a_builtin_qualifies_the_builtin(multi_platform):
    pkg, built, _ = multi_platform
    text = stubpy.render(pkg / built.name).text
    assert "def raw(self) -> builtins.bytes: ..." in _tile_members(text) and "import builtins" in text


def test_a_source_that_cannot_run_again_keeps_only_its_own_members(pattern_package):
    """The pure-Python-mode ``_pattern.py`` next to its build fails on a ``cython.cimports`` line."""
    pkg, _ = pattern_package
    shutil.copy(PACKAGE.parent / "in_place" / "_pattern.py", pkg / "_pattern.py")
    text = stubpy.render(pkg / "_pattern.py").text
    tile = _tile_members(text)
    for added in ("__new__", "__reduce__", "__reduce_cython__", "__setstate__", "__setstate_cython__"):
        assert added not in tile
    assert "GetSetDescriptorType" not in text and "cython_function_or_method" not in text
    assert "@property\n    def width(self) -> int: ..." in tile and "def fill(" in tile


def test_pure_mode_cython_types_become_python_types(pattern_package):
    pkg, _ = pattern_package
    shutil.copy(PACKAGE.parent / "in_place" / "_pattern.py", pkg / "_pattern.py")
    for config in (None, stubpy.Config(imports="none")):
        text = stubpy.render(pkg / "_pattern.py", config=config).text
        assert "cython" not in text
        assert "def set_num_threads(n: int) -> None: ..." in text and "bilinear: bool = True" in text
        assert "def __init__(self, tile: Buffer) -> None: ..." in text and "from typing_extensions import Buffer" in text


def test_pure_mode_source_without_its_build_gets_python_types(tmp_path):
    pkg = tmp_path / "rasterlib"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    shutil.copy(PACKAGE.parent / "in_place" / "_pattern.py", pkg / "_pattern.py")
    text = stubpy.render(pkg / "_pattern.py", config=stubpy.Config(imports="none")).text
    assert "cython" not in text and "out: Buffer," in text and "inv: Buffer," in text


def test_a_class_only_the_hand_stub_declares_is_written_with_its_decorator(pattern_package):
    """``hand/_geometry.pyi`` beside the built ``_geometry``: ``PointLike`` exists only for type checkers."""
    pkg, _ = pattern_package
    built = _built("_geometry")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    shutil.copy(built, pkg / built.name)
    shutil.copy(PACKAGE.parent / "hand" / "_geometry.pyi", pkg / "_geometry.pyi")
    text = stubpy.render(pkg / built.name).text
    assert "@type_check_only\nclass PointLike(Protocol):\n    x: float\n    y: float\n" in text
    assert "def quadrant(point: PointLike) -> int: ..." in text
    assert text.count("class PointLike") == 1


def test_a_callable_object_the_hand_stub_types_is_a_variable_of_that_type(pattern_package):
    """numpy's ufuncs: ``blend`` is a callable object the hand stub declares ``Final[_Blend[L["blend"]]]``. It was
    written ``def blend(x, /) -> float`` from its docstring with the variable's type as its return, and ``L["blend"]``
    lost its quotes (``L`` is ``Literal`` imported under another name)."""
    pkg, _ = pattern_package
    built = _built("_geometry")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    shutil.copy(built, pkg / built.name)
    shutil.copy(PACKAGE.parent / "hand" / "_geometry.pyi", pkg / "_geometry.pyi")
    text = stubpy.render(pkg / built.name).text
    assert 'blend: _Blend[Literal["blend"]]\n' in text and "def blend" not in text, text
    assert "from typing import" in text and "Literal" in text and " as L" not in text


def test_a_signature_line_returning_a_bare_tuple_states_no_return(pattern_package):
    """``handler_version(a) -> int,None`` (numpy's ``get_handler_version``) gave ``-> (int, None)``, which no type
    checker takes; whether it means a tuple or one of them is unknown, so the return is left out."""
    pkg, _ = pattern_package
    built = _built("_geometry")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    shutil.copy(built, pkg / built.name)
    text = stubpy.render(pkg / built.name).text
    assert "def handler_version(a): ..." in text, text


def test_a_hand_stub_gives_the_signatures_a_binding_does_not_state(pattern_package):
    """Built without its C source beside it, ``_geometry`` states no signature; the hand stub's are used."""
    pkg, _ = pattern_package
    built = _built("_geometry")
    if built is None:
        pytest.skip("rasterlib is not built for this interpreter")
    shutil.copy(built, pkg / built.name)
    shutil.copy(PACKAGE.parent / "hand" / "_geometry.pyi", pkg / "_geometry.pyi")
    text = stubpy.render(pkg / built.name).text
    assert "def distance(a: Point, b: Point) -> float: ..." in text
    assert "def __init__(self, x: float = 0.0, y: float = 0.0) -> None: ..." in text
    assert "def scale(self, factor: float, /) -> Point: ..." in text
    assert "def lerp(*args: Any, **kwargs: Any) -> Any: ..." in text  # the hand stub leaves it out
