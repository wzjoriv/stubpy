"""Class attribute lines of a live class: an override or a runtime-only value a base declares is inherited."""
from __future__ import annotations

from stubpy.emit._members.class_attrs import source_annotations
from tests.conftest import make_stub_ctx

_STRIPPING = """
from typing import ClassVar

class Meta(type):
    def __new__(mcs, name, bases, ns):
        cls = super().__new__(mcs, name, bases, ns)
        cls.__annotations__ = {}
        cls.config = dict(ns.get("config", {}))
        return cls

class Base(metaclass=Meta):
    config: ClassVar[dict] = {}

class Child(Base):
    config = {"a": 1}

class Grandchild(Child):
    pass
"""


def _class(stub: str, name: str) -> str:
    return stub.split(f"class {name}(", 1)[1].split("\nclass ", 1)[0]


def test_an_annotation_the_metaclass_drops_is_kept():
    stub, _ = make_stub_ctx(_STRIPPING)
    assert "config: ClassVar[dict]" in _class(stub, "Base")


def test_an_unannotated_override_of_a_base_classvar_is_inherited():
    stub, _ = make_stub_ctx(_STRIPPING)
    assert "config" not in _class(stub, "Child")


def test_a_runtime_only_value_a_base_holds_is_inherited():
    stub, _ = make_stub_ctx(_STRIPPING)
    assert "config" not in _class(stub, "Grandchild")


def test_a_runtime_only_value_no_base_holds_is_kept():
    stub, _ = make_stub_ctx("""
        def tag(cls):
            cls.label = "x"
            return cls

        @tag
        class Tagged:
            pass
    """)
    assert "label: str" in stub


def test_an_external_base_value_is_inherited():
    stub, _ = make_stub_ctx("""
        from string import Template

        class Percent(Template):
            delimiter = "%"
    """)
    assert "delimiter" not in stub and "pattern" not in stub


def test_source_annotations_reads_only_emptied_classes():
    class Plain:
        x: int
    assert source_annotations(Plain) == frozenset()
