"""``default_inference``: compiled text-signature defaults type nothing unless it is ``"all"``."""
from __future__ import annotations

import pytest

from stubpy.cli.commands import config_from_args
from stubpy.cli.parser import build_parser
from stubpy.config import Config, DefaultInference
from tests.conftest import make_stub_ctx

from .fakes import FakeBuiltin, fake_module
from .test_introspect import _render


class Scalar:
    """A compiled type whose constructor signature is a docstring line."""

    __init__ = FakeBuiltin("__init__", "__init__(self, value=0, /)\n\nA scalar.")


Scalar.__module__ = "fakeext"


class CythonFunction(FakeBuiltin):
    """A Cython ``binding=True`` function: its defaults are real values beside a code object."""

    __code__ = None


def _compiled(value: str) -> str:
    module = fake_module(
        uniform=CythonFunction("uniform", "uniform(low=0.0, high=1.0)"),
        scale=FakeBuiltin("scale", "scale($module, x, factor=0, /)\n--\n", text_signature="($module, x, factor=0, /)"),
        clip=FakeBuiltin("clip", "clip(value=0.5, /)\n\nClip."),
        Scalar=Scalar,
    )
    return _render(module, default_inference=value)[0]


@pytest.mark.parametrize(("value", "typed"), [("source", False), ("all", True)])
def test_text_signature_defaults(value, typed):
    text = _compiled(value)
    assert ("def scale(x, factor: int = 0, /)" in text) is typed
    assert ("def scale(x, factor=0, /)" in text) is not typed
    assert ("def clip(value: float = 0.5, /)" in text) is typed
    assert ("def __init__(self, value: int = 0, /)" in text) is typed
    assert ("def __init__(self, value=0, /)" in text) is not typed


@pytest.mark.parametrize("value", ["source", "all"])
def test_annotated_and_cython_binding_signatures_keep_their_types(value):
    text = _compiled(value)
    assert "def make(n: int = 3) -> Widget: ..." in text
    assert "def uniform(low: float = 0.0, high: float = 1.0)" in text


SOURCE = '''
import math

__all__ = ["C", "f"]


class C:
    close = staticmethod(math.isclose)


def f(x=0): ...
'''


@pytest.mark.parametrize(("value", "typed"), [("source", False), ("all", True)])
def test_compiled_callable_in_python_module(value, typed):
    stub, _ = make_stub_ctx(SOURCE, default_inference=value)
    assert ("rel_tol: float = 1e-09" in stub) is typed
    assert "def f(x: int = 0)" in stub


def test_config_values():
    assert Config().default_inference is DefaultInference.SOURCE
    assert Config.from_dict({"default-inference": "ALL"}).default_inference is DefaultInference.ALL
    with pytest.raises(ValueError, match="'source', 'all'"):
        Config(default_inference="none")


@pytest.mark.parametrize("value", ["source", "all"])
def test_cli_option(value):
    args = build_parser().parse_args(["generate", "pkg", "--default-inference", value])
    assert config_from_args(args).default_inference is DefaultInference(value)
