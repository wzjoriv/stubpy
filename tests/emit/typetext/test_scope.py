"""Names the module or the class being written shadows are bound as ``builtins.X`` or under an import alias there."""
from __future__ import annotations

import pytest

from stubpy.emit.typetext import MemberKind, class_scope, written_type
from stubpy.emit.typetext._binder import SHADOWED
from stubpy.state.context import StubContext


def _written(text: str, ctx: StubContext) -> str:
    return written_type(MemberKind.RETURN, text, ctx)


def test_a_builtin_a_member_shadows_is_qualified_only_inside_the_class():
    ctx = StubContext()
    with class_scope({"dict"}, ctx):
        assert _written("dict[str, int] | None", ctx) == "builtins.dict[str, int] | None"
    assert ctx.extra_imports == {"builtins": "import builtins"}
    assert _written("dict[str, int]", ctx) == "dict[str, int]"


def test_an_import_a_member_shadows_is_imported_under_an_alias():
    ctx = StubContext()
    ctx.import_map["date"] = "from datetime import date"
    with class_scope({"date"}, ctx):
        assert _written("date", ctx) == "_date"
    assert ctx.extra_imports == {"_date": "from datetime import date as _date"}


@pytest.mark.parametrize(("statement", "name", "written", "imported"), [
    ("import socket", "socket", "_socket.socket", "import socket as _socket"),
    ("import numpy as np", "np", "_np.socket", "import numpy as _np"),
    ("from . import box", "socket", None, None),
    ("from . import socket", "socket", "_socket.socket", "from . import socket as _socket"),
    ("from _pytest import _timing", "_timing", "_timing_.socket", "from _pytest import _timing as _timing_"),
])
def test_a_module_a_member_shadows_is_imported_under_an_alias(statement, name, written, imported):
    """tornado's ``socket: socket.socket``, rich's ``box: box.Box`` (``from . import box``): the member hides the
    module in the class body. An alias never starts with ``__``, which a class body would mangle."""
    ctx = StubContext()
    ctx.import_map[name] = statement
    with class_scope({name}, ctx):
        text = _written(f"{name}.socket", ctx)
    if written is None:
        assert text == f"{name}.socket"
    else:
        assert text == written and ctx.extra_imports[written.split(".")[0]] == imported


def test_a_module_level_name_shadows_builtins_in_every_class():
    ctx = StubContext()
    token = SHADOWED.set((ctx, frozenset({"list"}), frozenset()))
    try:
        assert _written("list[str]", ctx) == "builtins.list[str]"
        with class_scope({"items"}, ctx):
            assert _written("list[str]", ctx) == "builtins.list[str]"
    finally:
        SHADOWED.reset(token)


def test_qualified_text_is_not_qualified_again():
    ctx = StubContext()
    with class_scope({"bytes"}, ctx):
        once = _written("bytes", ctx)
        assert _written(once, ctx) == "builtins.bytes"


def test_a_nested_class_does_not_see_its_outer_class_members():
    ctx = StubContext()
    with class_scope({"set"}, ctx), class_scope({"other"}, ctx):
        assert _written("set[int]", ctx) == "set[int]"
