"""Staging keeps ``ctx.bindings`` in step with ``ctx.extra_imports``."""
from __future__ import annotations

from stubpy.emit.typetext import Binder, Binding, TypeText, accept, staged
from stubpy.state.context import StubContext


def test_staged_bindings_stay_out_of_the_context():
    ctx = StubContext()
    with staged(ctx) as stage:
        Binder(ctx).record(Binding("types.MappingProxyType", "import types"))
    assert ctx.bindings == {} and ctx.extra_imports == {}
    assert stage.bindings == {"types": Binding("types.MappingProxyType", "import types")}


def test_accepted_imports_are_kept_as_bindings():
    ctx = StubContext()
    assert accept(TypeText("Any", {"Any": "from typing import Any"}), ctx) == "Any"
    Binder(ctx).record_import("Any", "from typing_extensions import Any", overwrite=False)
    assert ctx.bindings == {"Any": Binding("Any", "from typing import Any")}


def test_a_staged_block_sees_the_imports_of_the_stub_it_is_accepted_into():
    from stubpy.emit.typetext._binder import is_imported

    ctx = StubContext()
    ctx.extra_imports["Sink"] = "from .sinks import Sink"
    with staged(ctx):
        assert is_imported("Sink", ctx) and not is_imported("Other", ctx)
    assert not is_imported("Other", ctx)
