"""Private class members a module's stub keeps because another module of the run reads them."""
from __future__ import annotations

from stubpy.core._stubtext.requested import requested_names
from stubpy.resolve.static import SourceIndex

_BASE = ("class Registry:\n    store: 'Registry'\n    def _add(self): ...\n    def _own(self):\n        self._add()\n"
         "class Child(Registry):\n    def _child(self): ...\n")


def _package(tmp_path, **modules: str):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    for name, code in {"base": _BASE, **modules}.items():
        (pkg / f"{name}.py").write_text(code)
    return pkg, sorted(pkg.glob("*.py"))


def _members(found, pkg) -> set[str]:
    return {n for n in found.get((pkg / "base.py").resolve(), set()) if ":" in n}


def test_a_subclass_in_another_module_keeps_the_member_on_its_definer(tmp_path):
    pkg, files = _package(tmp_path, sub="from .base import Child\nclass Sub(Child):\n"
                                        "    def f(self):\n        self._add(); super()._child()\n")
    assert _members(requested_names(files, SourceIndex(), members=True), pkg) == {"Registry:_add", "Child:_child"}


def test_instances_classes_and_annotations_resolve_their_receiver(tmp_path):
    pkg, files = _package(tmp_path,
                          inst="from .base import Registry\nREG = Registry()\nREG._add()\n",
                          user="from pkg import base\nfrom .inst import REG\n"
                               "def f(r: 'base.Child | None'):\n    r._child(); REG.store._add\n"
                               "base.Registry._own\n")
    found = requested_names(files, SourceIndex(), members=True)
    assert _members(found, pkg) == {"Registry:_add", "Child:_child", "Registry:_own"}


def test_reads_in_the_defining_module_or_on_unknown_receivers_keep_nothing(tmp_path):
    pkg, files = _package(tmp_path, user="def f(x):\n    x._add(); thing._own\n")
    assert _members(requested_names(files, SourceIndex(), members=True), pkg) == set()


def test_members_are_not_scanned_unless_asked(tmp_path):
    pkg, files = _package(tmp_path, sub="from .base import Registry\nclass Sub(Registry):\n"
                                        "    def f(self):\n        self._add()\n")
    assert _members(requested_names(files, SourceIndex()), pkg) == set()
