"""--typecheck: a checker's errors become WARNINGs on the stubs they belong to."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from stubpy import Config, Level, generate
from stubpy.core._writing import typecheck as _typecheck


def _package(root: Path) -> Path:
    pkg = root / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "good.py").write_text("x: int = 1\n")
    (pkg / "bad.py").write_text("import mod_missing\ny: mod_missing.Thing\n")
    return pkg


def test_errors_attach_to_their_stub(tmp_path, monkeypatch):
    out = tmp_path / "out"

    def fake(paths, version):
        bad = next(p for p in paths if p.name == "bad.pyi")
        return "mypy", [(bad, "2", 'Name "mod_missing.Thing" is not defined', "name-defined")]

    monkeypatch.setattr(_typecheck, "_run", fake)
    report = generate(_package(tmp_path), out, config=Config(imports="none", typecheck=True))
    warned = {r.output.name: [d for d in r.diagnostics if d.stage.value == "typecheck"] for r in report.results}
    assert [d.level for d in warned["bad.pyi"]] == [Level.WARNING]
    assert "line 2" in warned["bad.pyi"][0].message and not warned["good.pyi"]
    assert report.summary().endswith("1 type error in the stubs.")
    assert report.ok
    (tmp_path / "s").mkdir()
    strict = generate(_package(tmp_path / "s"), tmp_path / "s_out",
                      config=Config(imports="none", typecheck=True, strict=True))
    assert [r.output.name for r in strict.failed] == ["bad.pyi"]


def test_no_checker_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(_typecheck, "_run", lambda paths, version: None)
    report = generate(_package(tmp_path), tmp_path / "out", config=Config(imports="none", typecheck=True))
    assert "type check skipped" in report.summary()


def test_parse_mypy_and_pyright(tmp_path):
    mypy = _typecheck._parse("pkg/m.pyi:3: error: Bad  [misc]", _typecheck._MYPY_LINE, tmp_path)
    pyright = _typecheck._parse("  pkg/m.pyi:4:5 - error: Bad thing (reportGeneralTypeIssues)",
                                _typecheck._PYRIGHT_LINE, tmp_path)
    assert mypy[0][1:] == ("3", "Bad", "misc")
    assert pyright[0][1:] == ("4", "Bad thing", "reportGeneralTypeIssues")
    assert mypy[0][0] == (tmp_path / "pkg" / "m.pyi").resolve()


def _stub_tree(root: Path) -> list[Path]:
    """``root/pyproject.toml`` above ``root/stubs/docutils``, whose ``b.pyi`` imports a name ``nodes.pyi`` defines.

    Package and module are named after ones typeshed has stubs for, as networkx's were: pyright resolved the
    import to those, which lack the name.
    """
    (root / "pyproject.toml").write_text("[project]\nname = 'demo'\n")
    pkg = root / "stubs" / "docutils"
    pkg.mkdir(parents=True)
    (pkg / "__init__.pyi").write_text("")
    (pkg / "nodes.pyi").write_text("SIZE_ADDED_BY_THIS_TEST: int\n")
    (pkg / "b.pyi").write_text("from docutils.nodes import SIZE_ADDED_BY_THIS_TEST as SIZE_ADDED_BY_THIS_TEST\n")
    return [pkg / "__init__.pyi", pkg / "nodes.pyi", pkg / "b.pyi"]


def test_pyright_is_given_the_stubs_import_root(tmp_path, monkeypatch):
    """pyright took the nearest pyproject.toml as its root, so the stubs' imports of each other did not resolve."""
    seen = {}

    def fake(argv, cwd, timeout):
        config = Path(argv[argv.index("-p") + 1])
        seen["config"] = json.loads(config.read_text(encoding="utf-8"))
        return None

    monkeypatch.setattr(_typecheck.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(_typecheck.shutil, "which", lambda name: "pyright")
    monkeypatch.setattr(_typecheck, "run_bounded", fake)
    _typecheck._run(_stub_tree(tmp_path), "3.10")
    assert seen["config"]["extraPaths"] == [str(tmp_path / "stubs")]


@pytest.mark.skipif(shutil.which("pyright") is None, reason="pyright is not installed")
def test_pyright_resolves_sibling_stubs(tmp_path, monkeypatch):
    monkeypatch.setattr(_typecheck.importlib.util, "find_spec", lambda name: None)
    checker, errors = _typecheck._run(_stub_tree(tmp_path), "3.10")
    assert checker == "pyright" and errors == []
