"""
Tests for the cached source harvest in stubpy.analysis.exports.
"""
from __future__ import annotations

import os

from stubpy.analysis.exports import harvest_file


def test_rewrite_with_same_mtime_is_reharvested(tmp_path):
    file = tmp_path / "m.py"
    file.write_text("class A: ...\n")
    stamp = os.stat(file).st_mtime_ns
    assert [c.name for c in harvest_file(file).classes] == ["A"]
    file.write_text("class B: ...\n")
    os.utime(file, ns=(stamp, stamp))
    assert [c.name for c in harvest_file(file).classes] == ["B"]


def test_public_home_prefers_the_ancestor_package_that_reexports_the_class(monkeypatch):
    import sys
    import types

    from stubpy.analysis.exports import public_home

    root, core = types.ModuleType("grouppkg"), types.ModuleType("grouppkg.core")
    Group = type("Group", (), {"__module__": "grouppkg.core"})
    root.Group = core.Group = Group
    monkeypatch.setitem(sys.modules, "grouppkg", root)
    monkeypatch.setitem(sys.modules, "grouppkg.core", core)
    assert public_home("grouppkg.core", "Group", Group) == "grouppkg"
    assert public_home("grouppkg.core", "Group", Group, "grouppkg.other") == "grouppkg.core"
    root.__all__ = ["Other"]
    assert public_home("grouppkg.core", "Group", Group) == "grouppkg.core"
    del root.__all__
    root.Group = type("Group", (), {})
    assert public_home("grouppkg.core", "Group", Group) == "grouppkg.core"
