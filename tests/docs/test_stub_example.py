"""The ``stub-example`` directive's generation and excerpts (docs/_ext/stub_example.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "docs" / "_ext"))
stub_example = pytest.importorskip("stub_example")  # needs Sphinx

SOURCE = '''class Base:
    def __init__(self, a: int, b: str = "x"): ...


class Widget(Base):
    @classmethod
    def create(cls, name: str, **kwargs):
        return cls(**kwargs)


def helper(**kwargs):
    return Base(**kwargs)
'''


def test_stub_of_generates_from_source_only():
    stub = stub_example.stub_of(SOURCE, "widgets.py")
    assert 'def create(cls, name: str, *, a: int, b: str = "x") -> Widget: ...' in stub


def test_stub_of_takes_a_nested_name():
    assert "VALUE: int" in stub_example.stub_of("VALUE: int = 1\n", "pkg/__init__.py")


def test_stub_of_reports_a_failed_run():
    with pytest.raises(RuntimeError, match="does not parse"):
        stub_example.stub_of("def broken(:\n", "broken.py")


def test_excerpt_keeps_the_named_definitions_in_stub_order():
    stub = stub_example.stub_of(SOURCE, "widgets.py")
    shown = stub_example.excerpt(stub, ["helper", "Widget"])
    assert shown.startswith("class Widget(Base):\n    @classmethod\n")
    assert "class Base" not in shown and shown.rstrip().endswith(") -> Base: ...")


def test_excerpt_names_a_missing_definition():
    with pytest.raises(ValueError, match="not in the stub: Gone"):
        stub_example.excerpt("def f() -> None: ...\n", ["Gone"])
