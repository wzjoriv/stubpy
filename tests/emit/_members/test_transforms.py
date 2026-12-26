"""A class decorator whose callee is a ``dataclass_transform`` function is kept, with only its literal arguments."""
from __future__ import annotations

import pytest

from tests.conftest import make_stub_ctx

SOURCE = """
    from typing import Any, Callable, TypeVar, dataclass_transform, overload

    C = TypeVar("C", bound=type)

    @overload
    @dataclass_transform()
    def component(target: C, /) -> C: ...
    @overload
    def component(name: str | None = None, /, *, frozen: bool = False) -> Callable[[C], C]: ...
    def component(target_or_name=None, /, *, frozen=False):
        return target_or_name if isinstance(target_or_name, type) else (lambda c: c)

    def label() -> str:
        return "x"

    @component("charts.bar")
    class Bar:
        data: Any
        width: float = 400

    @component
    class Line:
        smooth: bool = False

    @component(label(), frozen=True)
    class Pie:
        data: Any
"""


@pytest.mark.parametrize("imports", ["all", "none"])
def test_transform_decorator_is_kept_on_the_class(imports):
    stub, _ = make_stub_ctx(SOURCE, imports=imports)
    assert '@component("charts.bar")\nclass Bar' in stub.replace("'", '"'), stub
    assert "    width: float = ...\n" in stub
    assert "@component\nclass Line" in stub
    assert "@component(frozen=True)\nclass Pie" in stub
