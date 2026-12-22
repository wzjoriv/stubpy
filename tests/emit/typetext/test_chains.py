"""Dotted names through a module, made reachable in the stub being written."""
from __future__ import annotations

import types

from stubpy.config import Config
from stubpy.emit.typetext._chains import reachable_chains
from stubpy.resolve.static import SourceIndex
from stubpy.state.context import StubContext


def test_name_a_module_only_declares_for_c_is_unreachable_from_a_stub_without_source(tmp_path):
    (tmp_path / "arrays.py").write_text("def asarray(x): ...\n")
    module = types.ModuleType("arrays")
    module.__file__ = str(tmp_path / "arrays.py")
    index = SourceIndex()
    index.module_at(tmp_path / "arrays.py")
    ctx = StubContext(config=Config(), source_index=index)
    ctx.module_name, ctx.module_namespace = "ext", {"arrays": module}
    assert ctx.source_module is None
    assert reachable_chains("arrays.int64_t", ctx.module_namespace, ctx) is None
