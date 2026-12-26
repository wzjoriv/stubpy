"""Tests for :mod:`stubpy.emit._defs.decorated`."""
from __future__ import annotations

import pytest

from stubpy.emit._defs.decorated import callable_alias, callable_parts
from stubpy.resolve.static import SourceIndex
from tests.conftest import make_stub_ctx


@pytest.mark.parametrize(("text", "parts"), [
    ("Callable[Concatenate[S, P], S]", (("S",), "P", "S")),
    ("collections.abc.Callable[Concatenate[S, int, P], list[S]]", (("S", "int"), "P", "list[S]")),
    ("Callable[P, Awaitable[R]]", ((), "P", "Awaitable[R]")),
])
def test_a_paramspec_callable_splits_into_prefix_spec_and_return(text, parts):
    assert callable_parts(text) == parts


@pytest.mark.parametrize("text", ["Callable[[int], str]", "Callable[..., str]", "Callable", "F", None, "Callable[P"])
def test_anything_else_has_no_parts(text):
    assert callable_parts(text) is None


def test_a_callable_alias_is_found_through_imports(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "_t.py").write_text(
        "from typing import Callable, TypeVar\nT = TypeVar('T')\nTint = Callable[..., None]\n"
        "Gen = Callable[..., T]\nNum = int\n")
    (tmp_path / "pkg" / "use.py").write_text("from ._t import Tint, Gen, Num\n")
    index = SourceIndex()
    use = index.module_at(tmp_path / "pkg" / "use.py")
    assert callable_alias(index, use, "Tint")
    assert not callable_alias(index, use, "Gen") and not callable_alias(index, use, "Num")


_INSTANCE = """
    from typing import Callable, Final, ParamSpec, Protocol, overload

    P = ParamSpec("P")

    class Effect(Protocol[P]):
        def __call__(self, *args: P.args, **kwargs: P.kwargs) -> None: ...
        def preview(self) -> str: ...

    class Undoable(Protocol):
        def __call__(self) -> None: ...
        def undo(self) -> None: ...

    class Presets:
        @overload
        def register(self, item: Callable[P, None], /, *, name: str | None = None) -> Effect[P]: ...
        @overload
        def register(self, /, *, name: str | None = None) -> Callable[[Callable[P, None]], Effect[P]]: ...
        def register(self, item=None, /, *, name=None): ...
        __call__ = register

    class History:
        def __call__(self, fn: Callable[[], None]) -> Undoable: ...

    def styled(fn: Callable[P, None]) -> Effect[P]: ...

    PRESETS = Presets()
    effect: Final = PRESETS
    history = History()

    @effect
    def fire(*, seed: int = 0) -> None: ...

    @history
    def smoke() -> None: ...

    @styled
    def glow(*, radius: float = 1.0) -> None: ...
"""


@pytest.mark.parametrize("imports", ["all", "none"])
def test_a_decorator_generic_in_the_defs_signature_stays_on_the_def(imports):
    stub, _ = make_stub_ctx(_INSTANCE, imports=imports)
    assert "@effect\ndef fire(*, seed: int = 0) -> None: ..." in stub, stub
    assert "@styled\ndef glow(*, radius: float = 1.0) -> None: ..." in stub
    assert "effect: Final[Presets]" in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_an_instance_decorator_returning_a_protocol_gives_the_name_that_type(imports):
    stub, _ = make_stub_ctx(_INSTANCE, imports=imports)
    assert "smoke: Undoable" in stub and "def smoke" not in stub, stub
