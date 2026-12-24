"""Tests for stubpy.analysis.loading."""
from __future__ import annotations

import tempfile
from pathlib import Path

from stubpy.analysis.loading import load_module
from stubpy.state.diagnostics import DiagnosticCollector, Stage


class TestLoaderDiagnostics:
    def test_file_not_found_recorded_in_diagnostics(self):
        d = DiagnosticCollector()
        try:
            load_module("/nonexistent/file.py", diagnostics=d)
        except FileNotFoundError:
            pass
        assert d.has_errors()
        assert d.errors[0].stage == Stage.LOAD

    def test_file_not_found_still_raises(self):
        d = DiagnosticCollector()
        raised = False
        try:
            load_module("/nonexistent/file.py", diagnostics=d)
        except FileNotFoundError:
            raised = True
        assert raised

    def test_without_diagnostics_raises(self):
        raised = False
        try:
            load_module("/nonexistent/file.py")
        except FileNotFoundError:
            raised = True
        assert raised

    def test_success_no_errors(self):
        d = DiagnosticCollector()
        with tempfile.NamedTemporaryFile(suffix=".py", mode="w",
                                         delete=False, encoding="utf-8") as f:
            f.write("x = 1\n")
            p = Path(f.name)
        mod, path, name = load_module(str(p), diagnostics=d)
        assert not d.has_errors()
        assert mod.x == 1

    def test_error_message_contains_path(self):
        d = DiagnosticCollector()
        try:
            load_module("/no/such/file.py", diagnostics=d)
        except FileNotFoundError:
            pass
        assert "no/such/file.py" in d.errors[0].message or "file.py" in d.errors[0].message

    def test_diagnostics_none_behaves_as_before(self):
        """None diagnostics should behave identically to the default."""
        raised = False
        try:
            load_module("/bad/path/file.py", diagnostics=None)
        except FileNotFoundError:
            raised = True
        assert raised


class TestFindImportTarget:
    def test_loose_script(self, tmp_path):
        from stubpy.analysis.loading import find_import_target
        (tmp_path / "s.py").write_text("")
        assert find_import_target(tmp_path / "s.py") is None

    def test_package_module_and_init(self, tmp_path):
        from stubpy.analysis.loading import find_import_target
        pkg = tmp_path / "ldpkg" / "sub"
        pkg.mkdir(parents=True)
        for f in (tmp_path / "ldpkg" / "__init__.py", pkg / "__init__.py", pkg / "m.py"):
            f.write_text("")
        assert find_import_target(pkg / "m.py") == (tmp_path, "ldpkg.sub.m")
        assert find_import_target(pkg / "__init__.py") == (tmp_path, "ldpkg.sub")

    def test_namespace_dirs_only_below_explicit_root(self, tmp_path):
        from stubpy.analysis.loading import find_import_target
        (tmp_path / "ns" / "inner").mkdir(parents=True)
        (tmp_path / "ns" / "inner" / "__init__.py").write_text("")
        (tmp_path / "ns" / "inner" / "m.py").write_text("")
        assert find_import_target(tmp_path / "ns" / "inner" / "m.py") == (tmp_path / "ns", "inner.m")
        assert find_import_target(tmp_path / "ns" / "inner" / "m.py", root=tmp_path) == (tmp_path, "ns.inner.m")

    def test_src_dir_is_a_root(self, tmp_path):
        from stubpy.analysis.loading import find_import_target
        pkg = tmp_path / "src" / "srcpkg"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("")
        assert find_import_target(pkg / "__init__.py", root=tmp_path) == (tmp_path / "src", "srcpkg")


class TestModuleLoader:
    def test_loads_once_and_cleans_up(self, tmp_path):
        import sys

        from stubpy.analysis.loading import ModuleLoader
        pkg = tmp_path / "ldpkg_once"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("from . import a\n")
        (pkg / "a.py").write_text("from .b import X\n")
        (pkg / "b.py").write_text("X = 1\n")
        with ModuleLoader(pkg) as loader:
            first = loader.load(pkg / "a.py")
            assert loader.load(pkg / "a.py") is first
            assert first.name == "ldpkg_once.a" and first.module.X == 1
            assert str(tmp_path) not in sys.path
        assert not any(name.startswith("ldpkg_once") for name in sys.modules)

    def test_system_exit_becomes_module_load_error(self, tmp_path):
        import pytest

        from stubpy.analysis.loading import ModuleLoader, ModuleLoadError
        (tmp_path / "quits.py").write_text("raise SystemExit(4)\n")
        with ModuleLoader() as loader, pytest.raises(ModuleLoadError, match="SystemExit: 4"):
            loader.load(tmp_path / "quits.py")

    def test_failed_parent_package_fails_fast(self, tmp_path):
        import pytest

        from stubpy.analysis.loading import ModuleLoader, ModuleLoadError
        pkg = tmp_path / "ldpkg_bad"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("raise ValueError('nope')\n")
        (pkg / "m.py").write_text("")
        with ModuleLoader(pkg) as loader:
            with pytest.raises(ValueError):
                loader.load(pkg / "__init__.py")
            with pytest.raises(ModuleLoadError, match="ldpkg_bad failed to import: ValueError: nope"):
                loader.load(pkg / "m.py")

    def test_a_build_of_the_file_itself_is_not_a_replacement(self, tmp_path, monkeypatch):
        """A mypyc package imports each module from its ``.pyd`` beside the ``.py``: the source is stubbed."""
        import types

        from stubpy.analysis.loading import ModuleLoader
        pkg = tmp_path / "ldpkg_mypyc"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")
        (pkg / "m.py").write_text("X = 1\n")
        built = types.ModuleType("ldpkg_mypyc.m")
        built.__file__ = str(pkg / "m.cp311-win_amd64.pyd")
        monkeypatch.setattr(ModuleLoader, "_import_dotted", lambda self, path, target: built)
        with ModuleLoader(pkg) as loader:
            loaded = loader.load(pkg / "m.py")
            assert loader.replacement(pkg / "m.py") is None
            assert loaded.module.X == 1


def test_a_rewrite_with_the_same_size_and_mtime_is_read_afresh(tmp_path):
    import os

    import stubpy

    src = tmp_path / "m.py"
    src.write_text("def f(x: int) -> int: ...\n")
    old = os.stat(src)
    assert "x: int" in stubpy.render(str(src)).text
    src.write_text("def f(x: str) -> int: ...\n")
    os.utime(src, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert "x: str" in stubpy.render(str(src)).text


def test_a_source_compiled_in_place_is_stubbed_from_the_source(tmp_path, monkeypatch):
    """mypyc and Cython leave ``mod.<abi>.pyd`` next to ``mod.py``: the build drops the generic bases."""
    import importlib.machinery
    import sys
    import types

    import stubpy

    pkg = tmp_path / "ldpkg_inplace"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "box.py").write_text(
        "from typing import Generic, TypeVar\nT = TypeVar('T')\n"
        "class Box(Generic[T]):\n    def get(self) -> T: ...\n"
    )
    built = types.ModuleType("ldpkg_inplace.box")
    built.__file__ = str(pkg / f"box{importlib.machinery.EXTENSION_SUFFIXES[0]}")
    built.Box = type("Box", (), {})
    monkeypatch.setitem(sys.modules, "ldpkg_inplace.box", built)
    text = stubpy.render(str(pkg / "box.py")).text
    assert "class Box(Generic[T]):" in text and "def get(self) -> T: ..." in text


def test_members_a_build_adds_are_not_stubbed(tmp_path, monkeypatch):
    """mypyc adds ``__new__``, ``__getstate__`` and ``__setstate__`` to the classes it compiles."""
    import importlib.machinery
    import sys
    import types

    import stubpy

    pkg = tmp_path / "ldpkg_added"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "box.py").write_text("class Box:\n    def get(self) -> int: ...\n")
    added = dict.fromkeys(("__new__", "__getstate__", "__setstate__"), lambda *args: None)
    built = types.ModuleType("ldpkg_added.box")
    built.__file__ = str(pkg / f"box{importlib.machinery.EXTENSION_SUFFIXES[0]}")
    built.Box = type("Box", (), {"__module__": "ldpkg_added.box", **added})
    monkeypatch.setitem(sys.modules, "ldpkg_added.box", built)
    text = stubpy.render(str(pkg / "box.py")).text
    assert "def get(self) -> int: ..." in text
    assert not any(name in text for name in added)


def test_members_a_build_adds_are_not_stubbed_when_the_source_cannot_run(tmp_path, monkeypatch):
    """The build is stubbed instead (zmq's ``_zmq.py`` fails on ``import cython``): only the members the source binds."""
    import importlib.machinery
    import sys
    import types

    import stubpy

    pkg = tmp_path / "ldpkg_unrunnable"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "box.py").write_text(
        "import ldpkg_missing\nclass Base:\n    def b(self) -> int: ...\n"
        "class Box(Base):\n    def get(self) -> int: ...\n    @property\n    def size(self) -> int: ...\n"
    )
    added = dict.fromkeys(("__new__", "__setstate__", "__reduce_cython__"), lambda *args: None)
    built = types.ModuleType("ldpkg_unrunnable.box")
    built.__file__ = str(pkg / f"box{importlib.machinery.EXTENSION_SUFFIXES[0]}")
    built.Base = type("Base", (), {"__module__": built.__name__, "b": lambda self: 0, **added})
    getset = vars(types.FunctionType)["__code__"]  # what Cython makes of a ``@property``
    built.Box = type("Box", (built.Base,), {"__module__": built.__name__, "get": lambda self: 0, "size": getset,
                                            **added})
    monkeypatch.setitem(sys.modules, "ldpkg_unrunnable.box", built)
    text = stubpy.render(str(pkg / "box.py")).text
    assert "def get(self) -> int: ..." in text and "def b(self) -> int: ..." in text
    assert "@property\n    def size(self) -> int: ..." in text
    assert not any(name in text for name in added) and "GetSetDescriptorType" not in text
