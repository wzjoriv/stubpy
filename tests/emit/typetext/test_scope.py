"""Names the module or the class being written shadows are bound as ``builtins.X`` or ``_module.X`` there."""
from __future__ import annotations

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


def test_an_import_a_member_shadows_is_module_qualified():
    ctx = StubContext()
    ctx.import_map["date"] = "from datetime import date"
    with class_scope({"date"}, ctx):
        assert _written("date", ctx) == "_datetime.date"
    assert ctx.extra_imports == {"_datetime": "import datetime as _datetime"}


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
