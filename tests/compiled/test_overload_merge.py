"""pybind11 overloads a type checker cannot tell apart collapse into one signature."""
from __future__ import annotations

from stubpy.config import Config
from stubpy.core._compiled import render_live_module
from stubpy.state.context import StubContext

from .fakes import FakeBuiltin, fake_module

DOC = (
    "read(*args, **kwargs)\nOverloaded function.\n\n"
    "1. read(cursor: int, out: typing.Annotated[numpy.typing.ArrayLike, numpy.int64]) -> None\n\n"
    "2. read(cursor: int, out: typing.Annotated[numpy.typing.ArrayLike, numpy.float64]) -> None\n\n"
    "3. read(cursor: int, out: typing.Annotated[numpy.typing.ArrayLike, numpy.int8]) -> int\n"
)


def test_dtype_overloads_with_one_return_type_merge_and_others_stay():
    text = render_live_module(fake_module(read=FakeBuiltin("read", DOC)), StubContext(config=Config()))
    assert text.count("@overload\ndef read(") == 2
    assert "def read(cursor: int, out: numpy.typing.ArrayLike) -> None" in text
    assert "out: Annotated[numpy.typing.ArrayLike, numpy.int8]) -> int" in text


def test_overloads_that_collapse_to_one_lose_the_overload_decorator():
    doc = DOC.rsplit("\n\n3.", 1)[0] + "\n"
    text = render_live_module(fake_module(read=FakeBuiltin("read", doc)), StubContext(config=Config()))
    assert text.count("def read(") == 1 and "@overload\ndef read(" not in text
