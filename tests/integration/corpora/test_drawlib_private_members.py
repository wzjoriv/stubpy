"""Private members the package's own modules read stay in the stub of the class that defines them."""
from __future__ import annotations

from pathlib import Path

import pytest

import stubpy
from stubpy import Config

CORPUS = Path(__file__).resolve().parents[3] / "corpora" / "drawlib" / "drawlib"


@pytest.mark.parametrize("imports", ["all", "none"])
def test_members_another_module_reads_are_kept_on_their_definer(tmp_path, imports):
    report = stubpy.generate(str(CORPUS), str(tmp_path), config=Config(imports=imports))
    assert report.ok, report.summary()
    base = (tmp_path / "drawlib" / "_internal" / "_plugins.pyi").read_text(encoding="utf-8")
    sub = (tmp_path / "drawlib" / "plugin_kinds.pyi").read_text(encoding="utf-8")
    assert "    def _add_builtin(self, name: str, plugin: Callable[..., object]) -> None: ..." in base
    assert "    def _clear(self) -> None: ..." in base  # read only through the module-level instance
    assert "_unused" not in base and "_plugins" not in base
    assert "_add_builtin" not in sub and "_local" not in sub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_a_named_tuple_keeps_a_used_private_method_but_not_a_class_attribute(tmp_path, imports):
    report = stubpy.generate(str(CORPUS), str(tmp_path), config=Config(imports=imports))
    assert report.ok, report.summary()
    stub = (tmp_path / "drawlib" / "_internal" / "_extent.pyi").read_text(encoding="utf-8")
    assert "    def _span(self) -> float: ..." in stub
    assert "_empty" not in stub  # an underscore name in a NamedTuple stub body would be a field


@pytest.mark.parametrize("imports", ["all", "none"])
def test_a_private_type_a_decorator_returns_stays_in_its_home_stub(tmp_path, imports):
    report = stubpy.generate(str(CORPUS), str(tmp_path), config=Config(imports=imports))
    assert report.ok, report.summary()
    rules = (tmp_path / "drawlib" / "visit_rules.pyi").read_text(encoding="utf-8")
    home = (tmp_path / "drawlib" / "_internal" / "_visits.pyi").read_text(encoding="utf-8")
    assert "visit_rename: _Visitor" in rules
    assert "class _Visitor(Protocol):" in home  # imported by visit_rules.pyi, so it must stay defined


@pytest.mark.parametrize("imports", ["all", "none"])
def test_a_subclass_keeps_its_override_of_a_kept_private_member(tmp_path, imports):
    report = stubpy.generate(str(CORPUS), str(tmp_path), config=Config(imports=imports))
    assert report.ok, report.summary()
    base = (tmp_path / "drawlib" / "_internal" / "_runners.pyi").read_text(encoding="utf-8")
    sub = (tmp_path / "drawlib" / "runner_kinds.pyi").read_text(encoding="utf-8")
    assert "def _execute(self) -> str: ..." in base
    assert "def _execute(self) -> str: ..." in sub  # else ShellRunner reads as abstract
    assert "_quiet" not in sub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_keep_used_private_off_drops_them(tmp_path, imports):
    config = Config(imports=imports, keep_used_private=False)
    report = stubpy.generate(str(CORPUS), str(tmp_path), config=config)
    assert report.ok, report.summary()
    base = (tmp_path / "drawlib" / "_internal" / "_plugins.pyi").read_text(encoding="utf-8")
    assert "_add_builtin" not in base and "_clear" not in base
