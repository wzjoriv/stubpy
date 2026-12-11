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
