"""A lazy re-export is imported from a module that really binds the object, whatever its ``__module__`` claims."""
from __future__ import annotations

import sys
import types

from stubpy.analysis.harvest import ImportInfo
from stubpy.core._stubtext.lazy import _importable, _runtime_import


def _modules(monkeypatch):
    def _merge(a: int, b: int) -> int:
        return a + b

    _merge.__module__ = "fakepkg"  # claims the root, which does not bind it
    _merge.__qualname__ = "_merge"
    root, impl, facade = (types.ModuleType(n) for n in ("fakepkg", "fakepkg._impl", "fakepkg.facade"))
    impl.merge = _merge
    facade.__package__ = "fakepkg"
    for m in (root, impl, facade):
        monkeypatch.setitem(sys.modules, m.__name__, m)
    return _merge, facade


def test_import_comes_from_the_module_that_binds_the_object(monkeypatch):
    obj, facade = _modules(monkeypatch)
    imp = _runtime_import(obj, "merge", facade)
    assert imp is not None and (imp.module, imp.name, imp.local) == ("._impl", "merge", "merge")


def test_no_import_when_no_module_binds_it(monkeypatch):
    obj, facade = _modules(monkeypatch)
    del sys.modules["fakepkg._impl"]
    assert _runtime_import(obj, "merge", facade) is None


def test_class_with_a_globals_slot_does_not_break_the_lookup(monkeypatch):
    class WithSlot:
        __slots__ = ("__globals__",)  # a member descriptor on the class, as some typing classes have

    WithSlot.__module__ = "fakepkg"
    facade = types.ModuleType("fakepkg.facade")
    facade.__package__ = "fakepkg"
    monkeypatch.setitem(sys.modules, "fakepkg", types.ModuleType("fakepkg"))
    assert _runtime_import(WithSlot, "WithSlot", facade) is None


def test_unfindable_target_is_not_importable(monkeypatch):
    _, facade = _modules(monkeypatch)
    assert _importable(ImportInfo("._impl", "merge", "merge"), facade)
    assert _importable(ImportInfo(None, "json.decoder", "decoder"), facade)
    assert not _importable(ImportInfo(None, "fakepkg.colors.Colormap", "Ramp"), facade)
    assert not _importable(ImportInfo("._impl", "missing", "missing"), facade)
    assert not _importable(ImportInfo(None, "no_such_top_level_module_xyz", "m"), facade)
