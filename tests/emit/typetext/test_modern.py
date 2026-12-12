"""Deprecated ``typing`` aliases are written in their modern forms."""
import textwrap

from stubpy.emit.typetext._modern import rewrite_typing_names
from tests.conftest import make_stub_ctx


class TestRewriteTypingNames:
    def test_renames_and_prefixes(self):
        text = "Callable[[List[Dict[str, typing.Tuple[int]]], ContextManager[str]], typing.Callable[[], None]]"
        assert rewrite_typing_names(text, lambda name: True)[0] == (
            "Callable[[list[dict[str, tuple[int]]], AbstractContextManager[str]], Callable[[], None]]"
        )

    def test_strings_and_attributes_untouched(self):
        text = "tuple['Dict', mod.Dict, other.Type]"
        assert rewrite_typing_names(text, lambda name: True) == (text, set())

    def test_names_not_from_typing_untouched(self):
        assert rewrite_typing_names("List[int] | typing.List[str]", lambda name: False) == ("List[int] | list[str]", {"list"})


def test_local_list_class_and_type_named_parameter():
    stub, _ = make_stub_ctx("""
        from typing import Type

        class List: ...
        class Box:
            def list(self) -> "list[int]": ...
        def f(a: List) -> List: ...
        def g(Type=None) -> Type[int]: ...
    """)
    assert "def f(a: List) -> List: ..." in stub and "def g(Type=None) -> type[int]: ..." in stub
    assert "import Type" not in stub and "builtins.builtins" not in stub


def test_stub_uses_modern_forms():
    """Python 3.13+ evaluates ``ContextManager[str]`` with its default exit type, ``bool | None``."""
    stub, _ = make_stub_ctx("""
        import typing
        from contextlib import contextmanager
        from typing import AsyncContextManager, Callable, ContextManager, Dict, Iterator, List, Optional, Pattern

        def run(cb: Callable[[int], None], items: List[Dict[str, int]]) -> Iterator[int]: ...
        def ctx(x: typing.Tuple[int, ...]) -> ContextManager[str]: ...
        def actx() -> AsyncContextManager[None]: ...
        def pat(p: Pattern[str], kind: typing.Type[int]) -> Optional[typing.FrozenSet[str]]: ...
        @contextmanager
        def opened(path: str) -> Iterator[str]:
            yield path
    """)
    stub = stub.replace(", bool | None]", "]")
    assert stub == textwrap.dedent("""\
        from collections.abc import Callable, Iterator
        from contextlib import (
            AbstractAsyncContextManager,
            AbstractContextManager,
            contextmanager,
        )
        from re import Pattern

        def run(cb: Callable[[int], None], items: list[dict[str, int]]) -> Iterator[int]: ...
        def ctx(x: tuple[int, ...]) -> AbstractContextManager[str]: ...
        def actx() -> AbstractAsyncContextManager[None]: ...
        def pat(p: Pattern[str], kind: type[int]) -> frozenset[str] | None: ...
        @contextmanager
        def opened(path: str) -> Iterator[str]: ...
    """)
