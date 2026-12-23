"""A compiled class whose ``__module__`` says ``builtins`` without being one (PyO3 without ``module=``), names a
module that is not loaded, or names a module that only imports it back (``set_module``)."""
from __future__ import annotations

import sys
import types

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


def test_class_set_to_a_home_that_imports_it_back_belongs_to_the_extension(tmp_path, monkeypatch):
    ext, other = types.ModuleType("setpkg._ext"), types.ModuleType("setpkg._other")
    Period = type("Period", (), {"__module__": "setpkg"})  # pandas' set_module: Period.__module__ == "pandas"
    Timestamp = type("Timestamp", (), {"__module__": "setpkg"})
    BusinessDay = type("BusinessDay", (), {"__module__": ext.__name__})
    vars(ext).update(Period=Period, Timestamp=Timestamp, BusinessDay=BusinessDay, BDay=BusinessDay)
    other.Timestamp = Timestamp
    for name, source in (("setpkg", "from setpkg._api import Period, Timestamp\n"),
                         ("setpkg._api", "from setpkg._ext import Period\nfrom setpkg._other import Timestamp\n")):
        path = tmp_path / f"{name}.py"
        path.write_text(source)
        module = types.ModuleType(name)
        module.__file__ = str(path)
        vars(module).update(Period=Period, Timestamp=Timestamp)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setitem(sys.modules, ext.__name__, ext)
    monkeypatch.setitem(sys.modules, other.__name__, other)
    text = render_live_module(ext, StubContext(config=Config()))
    assert "class Period" in text and "class Timestamp" not in text
    assert "\nBDay = BusinessDay" in text and text.count("class BusinessDay") == 1
