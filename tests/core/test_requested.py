"""Names a module's stub keeps because a sibling module of the run imports them."""
from __future__ import annotations

from stubpy.config import Config
from stubpy.core._compiled import render_live_module
from stubpy.core._stubtext.requested import member_names, requested_names
from stubpy.resolve.static import SourceIndex
from stubpy.state.context import StubContext

from ..compiled.fakes import FakeBuiltin, fake_module


def test_private_names_imported_from_an_extension_are_requested_from_it(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    ext = pkg / "_native.cp311-win_amd64.pyd"
    ext.write_bytes(b"")
    (pkg / "front.py").write_text("from ._native import _State, run\nfrom pkg._native import _limit\n")
    found = requested_names([pkg / "front.py", ext], SourceIndex())
    assert found == {ext.resolve(): {"_State", "run", "_limit"}}


def test_names_reached_through_an_extension_submodule_are_requested_as_dotted(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    ext = pkg / "_native.cp311-win_amd64.pyd"
    ext.write_bytes(b"")
    (pkg / "front.py").write_text("from pkg._native import errors as e\nfrom pkg._native.errors import _Code\n\n"
                                  "_Reason = e._Reason\n")
    found = requested_names([pkg / "front.py", ext], SourceIndex())
    assert found == {ext.resolve(): {"errors", "errors._Code", "errors._Reason"}}
    assert member_names(found[ext.resolve()], "errors") == {"_Code", "_Reason"}


def test_extension_stub_writes_a_requested_private_name():
    ctx = StubContext(config=Config())
    ctx.requested_names = {"_center"}
    text = render_live_module(fake_module(_center=FakeBuiltin("_center", "_center(a, /)")), ctx)
    assert "def _center(" in text


def test_private_names_reached_as_module_attributes_are_requested(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "base.py").write_text("class _Base: ...\nclass _Other: ...\n")
    ext = pkg / "_native.cp311-win_amd64.pyd"
    ext.write_bytes(b"")
    (pkg / "front.py").write_text(
        "from . import base\nimport pkg._native as native\n\n"
        "class A(base._Base):\n    def f(self, x: native._State) -> 'base._Other': ...\n"
        "    def g(self) -> base.__name__: ...\n"
    )
    found = requested_names([pkg / "front.py", pkg / "base.py", ext], SourceIndex())
    assert found == {(pkg / "base.py").resolve(): {"_Base", "_Other"}, ext.resolve(): {"_State"}}



def test_public_names_reached_as_module_attributes_are_requested(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "base.py").write_text("__all__ = ['limit']\nclass Base: ...\nAlias = Base\nlimit: int = 3\n")
    (pkg / "front.py").write_text(
        "from . import base\n\nclass A(base.Alias):\n    n: base.limit\n    def f(self) -> base.Base: ...\n"
    )
    found = requested_names([pkg / "front.py", pkg / "base.py"], SourceIndex())
    assert found == {(pkg / "base.py").resolve(): {"Alias", "Base", "limit"}}

def test_private_names_a_hand_stub_beside_an_extension_imports_are_requested(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "_typing.py").write_text("from ._shapes import _ShapeLike as _ShapeLike\n")
    (pkg / "_shapes.py").write_text("_ShapeLike = tuple[int, ...]\n")
    ext = pkg / "_native.cp311-win_amd64.pyd"
    ext.write_bytes(b"")
    (pkg / "_native.pyi").write_text("from pkg._typing import _ShapeLike\n\ndef run(shape: _ShapeLike) -> None: ...\n")
    found = requested_names([pkg / "_typing.py", pkg / "_shapes.py", ext], SourceIndex())
    assert found[(pkg / "_typing.py").resolve()] == {"_ShapeLike"}
