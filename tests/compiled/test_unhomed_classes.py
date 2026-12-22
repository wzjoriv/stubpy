"""A compiled class whose ``__module__`` says ``builtins`` without being one (PyO3 without ``module=``), or names a
module that is not loaded."""
from __future__ import annotations

from stubpy.config import Config
from stubpy.core._compiled import render_live_module
from stubpy.state.context import StubContext

from .fakes import fake_module


def test_class_claiming_builtins_belongs_to_the_module_holding_it():
    PySeries = type("PySeries", (), {"__module__": "builtins", "__doc__": "A series."})
    text = render_live_module(fake_module(PySeries=PySeries), StubContext(config=Config()))
    assert "class PySeries" in text


def test_class_claiming_a_module_that_is_not_loaded_belongs_to_the_module_holding_it():
    State = type("_State", (), {"__module__": "notloaded"})
    ctx = StubContext(config=Config())
    ctx.requested_names = {"_State"}
    assert "class _State" in render_live_module(fake_module(_State=State), ctx)


def test_real_builtins_stay_foreign():
    text = render_live_module(fake_module(dict=dict), StubContext(config=Config()))
    assert "class dict" not in text
