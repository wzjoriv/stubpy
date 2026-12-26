"""Methods a live class lists: one a metaclass sets is left to the base that declares it."""
from __future__ import annotations

from tests.conftest import make_stub_ctx

_INJECTING = """
import functools
from typing import Any, Callable, ClassVar

def _encode(obj: Any) -> Any:
    return obj

def _helper(self) -> int:
    return 1

class Meta(type):
    def __new__(mcs, name, bases, ns):
        cls = super().__new__(mcs, name, bases, ns)
        cls.encode = staticmethod(_encode)
        if name == "Child":
            cls.helper = _helper
        return cls

class Base(metaclass=Meta):
    encode: ClassVar[Callable[[Any], Any]] = lambda x: x

class Child(Base):
    pass

@functools.total_ordering
class Ordered(Base):
    def __eq__(self, other: object) -> bool: return True
    def __lt__(self, other: object) -> bool: return True
"""


def _class(stub: str, name: str) -> str:
    return stub.split(f"class {name}(", 1)[1].split("\nclass ", 1)[0].split("\n@", 1)[0]


def test_a_metaclass_set_method_a_base_declares_is_inherited():
    stub, _ = make_stub_ctx(_INJECTING)
    assert "encode" not in _class(stub, "Child")


def test_a_runtime_only_method_no_base_has_is_kept():
    stub, _ = make_stub_ctx(_INJECTING)
    assert "def helper(self) -> int" in _class(stub, "Child")


def test_methods_a_kept_class_decorator_adds_are_kept():
    stub, _ = make_stub_ctx(_INJECTING)
    assert "def __gt__" in _class(stub, "Ordered")


def test_methods_of_the_run_time_variant_of_a_branched_class_are_kept():
    stub, _ = make_stub_ctx("""
        from collections import ChainMap
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            class Deep(ChainMap):
                ...
        else:
            class Deep(ChainMap):
                def clear(self) -> None: ...
    """)
    assert "def clear(self) -> None" in stub
