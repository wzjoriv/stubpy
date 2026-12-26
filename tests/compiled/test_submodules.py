"""Submodules held as attributes of one extension (pybind11 ``def_submodule``, pyo3): a stub package and ``-m pkg.sub``."""
from __future__ import annotations

import enum
import importlib.machinery
import json
import sys
import types
from pathlib import Path

import pytest

import stubpy
from stubpy.analysis.loading import LoadedModule, ModuleLoader
from stubpy.core._stubtext.submodules import attribute_submodules, member_stub

from .fakes import FakeBuiltin

NAME = "extsub_fake"
BARE = "extbare_fake"


def _module(name: str, **members: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in members.items():
        setattr(module, key, value)
    return module


@pytest.fixture
def extension(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An extension file whose import gives ``extsub_fake`` with ``fft`` and ``fft.helpers`` attribute submodules."""
    path = tmp_path / (NAME + importlib.machinery.EXTENSION_SUFFIXES[0])
    path.write_bytes(b"")
    helpers = _module(f"{NAME}.fft.helpers", pad=FakeBuiltin("pad", "pad(n: int) -> int\n", module=f"{NAME}.fft.helpers"))
    fft = _module(f"{NAME}.fft", helpers=helpers,
                  forward=FakeBuiltin("forward", "forward(x: float) -> float\n", module=f"{NAME}.fft"))
    alias = _module("other.mod")
    top = _module(NAME, fft=fft, alias=alias, version=FakeBuiltin("version", "version() -> str\n", module=NAME))
    top.__file__ = str(path)
    original = ModuleLoader.load

    def load(self, filepath, diagnostics=None):
        if Path(filepath).resolve() == path.resolve():
            return LoadedModule(top, path, NAME)
        return original(self, filepath, diagnostics)

    monkeypatch.setattr(ModuleLoader, "load", load)
    monkeypatch.setitem(__import__("sys").modules, NAME, top)
    return path


@pytest.fixture
def bare_extension(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An extension whose ``errors`` submodule is named ``errors`` and is not in ``sys.modules``, as pyo3 builds it."""
    path = tmp_path / (BARE + importlib.machinery.EXTENSION_SUFFIXES[0])
    path.write_bytes(b"")

    class Mode:
        pass

    class _Reason(enum.Enum):
        UNSUPPORTED = 0

    Mode.__module__, Mode.__qualname__ = BARE, "Mode"
    _Reason.__module__, _Reason.__qualname__ = "errors", "_Reason"
    errors = _module("errors", _Reason=_Reason,
                     why=FakeBuiltin("why", f"why(mode: {BARE}.Mode) -> errors._Reason\n", module="errors"))
    top = _module(BARE, errors=errors, Mode=Mode, sys=sys,
                  check=FakeBuiltin("check", "check() -> errors._Reason\n", module=BARE))
    top.__file__ = str(path)
    original = ModuleLoader.load

    def load(self, filepath, diagnostics=None):
        if Path(filepath).resolve() == path.resolve():
            return LoadedModule(top, path, BARE)
        return original(self, filepath, diagnostics)

    monkeypatch.setattr(ModuleLoader, "load", load)
    monkeypatch.setitem(sys.modules, BARE, top)
    return path


def test_attribute_submodules_need_a_matching_name():
    top = _module("pkg", fft=_module("pkg.fft"), other=_module("elsewhere"), renamed=_module("pkg.fft"),
                  errors=_module("errors"), json=json)
    assert attribute_submodules(top) == ["fft", "errors"]


def test_submodules_with_their_own_file_are_not_attribute_submodules(tmp_path):
    top = _module("pkg", const=_module("pkg.const"), fft=_module("pkg.fft"))
    top.__file__ = str(tmp_path / "pkg" / "__init__.pyd")
    top.const.__file__ = str(tmp_path / "pkg" / "const.pyd")
    assert attribute_submodules(top) == ["fft"]


def test_member_stub():
    assert member_stub(Path("out/pkg.pyi"), "fft.helpers").as_posix() == "out/pkg/fft/helpers.pyi"


def test_generate_writes_a_stub_package(extension, tmp_path):
    out = tmp_path / "out"
    report = stubpy.generate(extension, out)
    assert report.ok
    written = sorted(p.relative_to(out).as_posix() for p in report.written)
    assert written == [f"{NAME}/__init__.pyi", f"{NAME}/fft/__init__.pyi", f"{NAME}/fft/helpers.pyi"]
    init = (out / NAME / "__init__.pyi").read_text(encoding="utf-8")
    assert "from . import fft as fft" in init and "def version() -> str: ..." in init
    assert "alias" not in init
    fft = (out / NAME / "fft" / "__init__.pyi").read_text(encoding="utf-8")
    assert "from . import helpers as helpers" in fft and "def forward(x: float) -> float: ..." in fft
    assert "def pad(n: int) -> int: ..." in (out / NAME / "fft" / "helpers.pyi").read_text(encoding="utf-8")


def test_check_compares_every_submodule(extension, tmp_path):
    out = tmp_path / "out"
    assert len(stubpy.check(extension, out).stale) == 3
    stubpy.generate(extension, out)
    assert stubpy.check(extension, out).ok


def test_render_dotted_submodule(extension):
    result = stubpy.render(f"{NAME}.fft.helpers")
    assert result.ok and result.module_name == f"{NAME}.fft.helpers"
    assert "def pad(n: int) -> int: ..." in result.text


def test_generate_dotted_submodule(extension, tmp_path):
    out = tmp_path / "out"
    report = stubpy.generate(f"{NAME}.fft", out)
    assert report.ok
    assert sorted(p.relative_to(out).as_posix() for p in report.written) == [
        f"{NAME}/fft/__init__.pyi", f"{NAME}/fft/helpers.pyi"]


def test_unknown_dotted_submodule_is_not_found(extension):
    with pytest.raises(ModuleNotFoundError):
        stubpy.render(f"{NAME}.missing")


def test_a_bare_named_submodule_is_written_as_a_stub_package(bare_extension, tmp_path):
    out = tmp_path / "out"
    report = stubpy.generate(bare_extension, out)
    assert report.ok, report.summary()
    assert sorted(p.relative_to(out).as_posix() for p in report.written) == [
        f"{BARE}/__init__.pyi", f"{BARE}/errors.pyi"]
    init = (out / BARE / "__init__.pyi").read_text(encoding="utf-8")
    assert "from . import errors as errors" in init and "-> _Reason: ..." in init, init
    assert f"from {BARE}.errors import _Reason" in init and "import sys" not in init
    errors = (out / BARE / "errors.pyi").read_text(encoding="utf-8")
    assert "class _Reason(Enum):" in errors and f"def why(mode: {BARE}.Mode) -> _Reason: ..." in errors, errors


def test_render_dotted_bare_named_submodule(bare_extension):
    result = stubpy.render(f"{BARE}.errors")
    assert result.ok and result.module_name == f"{BARE}.errors"
    assert "class _Reason(Enum):" in result.text


def test_a_single_stub_file_warns_that_submodules_are_left_out(bare_extension, tmp_path):
    report = stubpy.generate(bare_extension, tmp_path / "one.pyi")
    assert [p.name for p in report.written] == ["one.pyi"]
    assert any("submodules errors get no stub" in d.message for r in report.results for d in r.warnings)


def test_prune_removes_the_flat_stub_a_stub_package_replaces(bare_extension, tmp_path):
    out = tmp_path / "out"
    flat = out / f"{BARE}.pyi"
    flat.parent.mkdir()
    flat.write_text("def check() -> int: ...\n")  # written before the extension's submodules were stubbed
    report = stubpy.generate(tmp_path, out, config=stubpy.Config(prune=True))
    assert report.pruned == [flat.resolve()] and not flat.exists()
    assert (out / BARE / "__init__.pyi").is_file() and (out / BARE / "errors.pyi").is_file()


def test_in_place_the_stub_package_sits_beside_the_extension(bare_extension):
    report = stubpy.generate(bare_extension)
    folder = bare_extension.parent / BARE
    assert report.ok and sorted(report.written) == [folder / "__init__.pyi", folder / "errors.pyi"]
