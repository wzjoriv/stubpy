"""``render_type`` tries source, runtime and fallback in the order given, and leaves the context untouched."""
from __future__ import annotations

from typing import Optional

from stubpy.emit.typetext import (
    MemberKind,
    MemberType,
    SourceText,
    TypeText,
    accept,
    render_type,
    written_type,
)
from stubpy.state.context import StubContext


def _ctx() -> StubContext:
    ctx = StubContext()
    ctx.import_map["np"] = "import numpy as np"
    return ctx


def test_source_of_unknown_home_is_styled_and_bound_on_accept():
    ctx = _ctx()
    found = render_type(MemberType(MemberKind.PARAM, source=SourceText("Optional[np.ndarray]")), ctx)
    assert isinstance(found, TypeText) and found.text == "np.ndarray | None"
    assert ctx.extra_imports == {}
    assert accept(found, ctx) == "np.ndarray | None"
    assert ctx.extra_imports == {"np": "import numpy as np"}


def test_source_without_an_alias_falls_through_to_runtime():
    ctx = _ctx()
    member = MemberType(MemberKind.ATTRIBUTE, source=SourceText("Optional[int]", {"Optional": Optional}),
                        runtime=Optional[int])
    assert render_type(member, ctx).text == "int | None"


def test_a_return_keeps_source_whose_names_bind_else_takes_runtime():
    from decimal import Decimal

    ctx = _ctx()
    ctx.module_namespace = home = {"__name__": "m", "Optional": Optional}
    ctx.import_map["Optional"] = "from typing import Optional"
    kept = MemberType(MemberKind.RETURN, source=SourceText("Optional[int]", home), runtime=Optional[int])
    assert render_type(kept, ctx).text == "int | None"
    unbound = MemberType(MemberKind.RETURN, source=SourceText("Retired", home), runtime=Decimal)
    found = render_type(unbound, ctx)
    assert found.text == "Decimal" and dict(found.imports) == {"Decimal": "from decimal import Decimal"}


def test_order_is_followed():
    member = MemberType(MemberKind.ATTRIBUTE, runtime=int, fallback=SourceText("str"))
    assert render_type(member, _ctx()).text == "int"
    assert render_type(member, _ctx(), order=("fallback", "runtime")).text == "str"


def test_nothing_to_render_is_none():
    assert render_type(MemberType(MemberKind.FIELD), _ctx()) is None
    assert render_type(MemberType(MemberKind.FIELD, source=SourceText("")), _ctx()) is None


def test_an_empty_runtime_text_gives_way_to_a_later_step():
    import inspect
    member = MemberType(MemberKind.PARAM, runtime=inspect.Parameter.empty, fallback=SourceText("bytes"))
    assert render_type(member, _ctx()).text == "bytes"
    assert render_type(member, _ctx(), order=("runtime",)).text == ""


def test_accept_keeps_an_earlier_source_import_over_a_supplied_home():
    ctx = _ctx()
    ctx.extra_imports["Callable"] = "from typing import Callable"
    found = render_type(MemberType(MemberKind.PARAM, source=SourceText("Callable")), ctx)
    accept(found, ctx)
    assert ctx.extra_imports["Callable"] == "from typing import Callable"


def test_written_type_styles_and_binds_or_gives_empty():
    ctx = _ctx()
    assert written_type(MemberKind.BASE, "Optional[np.ndarray]", ctx) == "np.ndarray | None"
    assert ctx.extra_imports == {"np": "import numpy as np"}
    assert written_type(MemberKind.BASE, "Gone[int]", ctx) == ""
