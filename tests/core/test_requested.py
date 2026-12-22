"""Names a module's stub keeps because a sibling module of the run imports them."""
from __future__ import annotations

from stubpy.config import Config
from stubpy.core._compiled import render_live_module
from stubpy.core._stubtext.requested import requested_names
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


def test_extension_stub_writes_a_requested_private_name():
    ctx = StubContext(config=Config())
    ctx.requested_names = {"_center"}
    text = render_live_module(fake_module(_center=FakeBuiltin("_center", "_center(a, /)")), ctx)
    assert "def _center(" in text
