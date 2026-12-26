"""Class attribute lines read from source: an unannotated override of an annotated base attribute is inherited."""
from __future__ import annotations

from tests.conftest import make_stub_ctx


def test_override_of_an_annotated_base_attribute_is_inherited_without_importing():
    stub, _ = make_stub_ctx("""
        from typing import ClassVar

        class Base:
            config: ClassVar[dict[str, object]] = {}

        class Child(Base):
            config = {"a": 1}
            other = 1
    """, imports="none")
    child = stub.split("class Child(", 1)[1]
    assert "config" not in child and "other: int" in child


def test_override_of_an_external_base_attribute_is_inherited_without_importing():
    stub, _ = make_stub_ctx("""
        from string import Template

        class Percent(Template):
            delimiter = "%"
            other = 1
    """, imports="none")
    percent = stub.split("class Percent(", 1)[1]
    assert "delimiter" not in percent and "other: int" in percent
