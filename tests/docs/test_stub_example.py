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


PACKAGE = '''# pkg/_types.py
VerifyType = bool | str

# pkg/api.py
from . import _types as _t

def get(url: str, verify: _t.VerifyType = True) -> None: ...
'''


def test_split_files_reads_one_file_per_header():
    files = stub_example.split_files(PACKAGE, "example.py")
    assert list(files) == ["pkg/_types.py", "pkg/api.py"]
    assert files["pkg/_types.py"] == "VerifyType = bool | str\n"


def test_stub_of_a_package_file_imported():
    stub = stub_example.stub_of(PACKAGE, "pkg/api.py", imports=True)
    assert "def get(url: str, verify: bool | str = True) -> None: ..." in stub


def test_a_name_that_is_not_one_of_the_files_is_reported():
    with pytest.raises(ValueError, match="is not one of the files"):
        stub_example.target_of(stub_example.split_files(PACKAGE, "x.py"), "pkg/other.py")


MERGE = '''# api.py
def ping(host: str, retries: int = 3) -> bool:
    return True


def pong() -> None: ...
# api.pyi
# stubpy: manual begin
def ping(host: str) -> bool: ...  # hand-narrowed
# stubpy: manual end
'''


def test_merged_of_keeps_manual_blocks_and_adds_new_definitions():
    path, existing, merged = stub_example.merged_of(stub_example.split_files(MERGE, "example.py"), "api.py")
    assert path == "api.pyi" and existing.startswith("# stubpy: manual begin")
    assert "def ping(host: str) -> bool: ...  # hand-narrowed" in merged and "retries" not in merged
    assert "def pong() -> None: ..." in merged


def test_merged_of_needs_one_stub_on_disk():
    with pytest.raises(ValueError, match=r"exactly one"):
        stub_example.merged_of({"api.py": "x = 1\n"})
