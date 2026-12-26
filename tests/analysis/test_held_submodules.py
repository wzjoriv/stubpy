"""Submodules an extension builds with no file: recognised by name, and found back from a bare ``__name__``."""
from __future__ import annotations

import enum
import importlib.machinery
import sys
import types

import pytest

from stubpy.analysis.exports import loaded_module
from stubpy.analysis.held_submodules import held_home, is_held_submodule


def _extension(name: str, monkeypatch: pytest.MonkeyPatch, **members: object) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = f"/nowhere/{name.rpartition('.')[2]}{importlib.machinery.EXTENSION_SUFFIXES[0]}"
    for key, value in members.items():
        setattr(module, key, value)
    monkeypatch.setitem(sys.modules, name, module)
    return module


def test_bare_and_dotted_names_are_held():
    ext = {"__name__": "pkg._ext", "__file__": "/nowhere/_ext.pyd",
           "errors": types.ModuleType("errors"), "fft": types.ModuleType("pkg._ext.fft")}
    assert is_held_submodule(ext, "errors") and is_held_submodule(ext, "fft")


def test_modules_that_import_or_have_files_are_not_held(monkeypatch):
    own_file = types.ModuleType("const")
    own_file.__file__ = "/nowhere/const.pyd"
    registered = types.ModuleType("registered_fake")
    monkeypatch.setitem(sys.modules, "registered_fake", registered)
    ext = {"__name__": "pkg._ext", "sys": sys, "const": own_file, "registered_fake": registered,
           "renamed": types.ModuleType("errors"), "errors": "errors"}
    assert not any(is_held_submodule(ext, key) for key in ext)
    assert not is_held_submodule(ext, "missing")


def test_held_home_finds_nested_bare_submodules(monkeypatch):
    inner = types.ModuleType("inner_fake")
    errors = types.ModuleType("errors_fake")
    errors.inner_fake = inner
    _extension("pkg_fake._ext", monkeypatch, errors_fake=errors)
    assert held_home("errors_fake") == "pkg_fake._ext.errors_fake"
    assert held_home("inner_fake") == "pkg_fake._ext.errors_fake.inner_fake"


def test_held_home_refuses_a_name_two_extensions_hold(monkeypatch):
    _extension("one_fake", monkeypatch, errors_fake=types.ModuleType("errors_fake"))
    _extension("two_fake", monkeypatch, errors_fake=types.ModuleType("errors_fake"))
    assert held_home("errors_fake") is None


def test_loaded_module_of_a_class_claiming_a_bare_submodule(monkeypatch):
    errors = types.ModuleType("errors_fake")

    class Reason(enum.Enum):
        A = 0

    Reason.__module__ = "errors_fake"
    errors.Reason = Reason
    _extension("pkg_fake._ext", monkeypatch, errors_fake=errors)
    assert loaded_module("errors_fake", "Reason", Reason) == "pkg_fake._ext.errors_fake"
    assert loaded_module("errors_fake", "Reason", object()) == "errors_fake"


def test_held_home_of_an_object_picks_the_submodule_holding_it(monkeypatch):
    marker = object()
    _extension("one_fake", monkeypatch, errors_fake=types.ModuleType("errors_fake"))
    holder = types.ModuleType("errors_fake")
    holder.Reason = marker
    _extension("two_fake", monkeypatch, errors_fake=holder)
    assert held_home("errors_fake", "Reason", marker) == "two_fake.errors_fake"
    assert held_home("errors_fake", "Reason", object()) is None
