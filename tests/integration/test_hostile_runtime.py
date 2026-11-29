"""Runtime objects that misbehave when inspected must not cost the stub its symbols."""
from __future__ import annotations

import textwrap

from stubpy import generate

MODULE = '''
class Ambiguous:
    """Answers every attribute with itself and refuses truth testing, like a dataframe expression."""
    def __getattribute__(self, name):
        return self
    def __bool__(self):
        raise TypeError("the truth value is ambiguous")
    def __call__(self, *args, **kwargs):
        return self


class _Missing:
    """A lazy optional dependency that raises on any attribute access."""
    def __getattr__(self, name):
        raise ModuleNotFoundError("requires an optional module")


col = Ambiguous()
optional = _Missing()


def total(*names: str, **kwargs) -> int:
    return col(*names, **kwargs).sum()


def convert(value: \"optional.Table\") -> int:
    return 0
'''


def test_hostile_objects_keep_every_function(tmp_path):
    src = tmp_path / "hostile.py"
    src.write_text(textwrap.dedent(MODULE))
    out = tmp_path / "out"
    report = generate(src, out)
    stub = (out / "hostile.pyi").read_text()
    assert "def total(" in stub and "def convert(" in stub
    assert not [d for r in report.results for d in r.diagnostics if "emission failed" in d.message]


ENDLESS = '''
class Lazy:
    """Makes up a new callable for every attribute it is asked for, like dask's Delayed."""
    def __init__(self, parent=None):
        self.parent = parent  # each new object keeps the chain alive, so no id is reused

    def __getattr__(self, name):
        return Lazy(self)

    def __call__(self, *args):
        return Lazy(self)


def delayed(fn):
    return Lazy()


@delayed
def run(n: int) -> int:
    return n
'''


def test_a_getattr_that_makes_up_wrappers_is_not_followed_forever(tmp_path):
    src = tmp_path / "graph.py"
    src.write_text(ENDLESS)
    generate(src, tmp_path / "out")
    assert "run: Lazy" in (tmp_path / "out" / "graph.pyi").read_text()


GROWING = '''
class lazyclassproperty:
    """Caches its value on the owner class when read, like pyparsing's unicode sets."""
    def __init__(self, fn):
        self.fn = fn

    def __get__(self, obj, cls):
        value = self.fn(cls)
        setattr(cls, "_cached_" + self.fn.__name__, value)
        return value


class Charset:
    LIMIT = 3

    @lazyclassproperty
    def chars(cls):
        return "abc"
'''


def test_a_class_dictionary_that_grows_while_read_is_stubbed(tmp_path):
    src = tmp_path / "sets.py"
    src.write_text(GROWING)
    generate(src, tmp_path / "out")
    assert "LIMIT: int" in (tmp_path / "out" / "sets.pyi").read_text()


def test_quoted_forward_references_inside_unions_lose_both_quotes(tmp_path):
    src = tmp_path / "nodes.py"
    src.write_text("from typing import Literal, TypeVar\nT = TypeVar('T')\n"
                   "def pick(x: 'T' | None = None, mode: Literal['a', 'b'] = 'a') -> None: ...\n")
    generate(src, tmp_path / "out", config=__import__("stubpy").Config(imports="none"))
    stub = (tmp_path / "out" / "nodes.pyi").read_text()
    assert "x: T | None = None" in stub and "Literal['a', 'b']" in stub


def test_methods_set_under_names_a_stub_cannot_spell_are_left_out(tmp_path):
    src = tmp_path / "loops.py"
    src.write_text("class Loops:\n    def ok(self) -> None: ...\n\n"
                   "setattr(Loops, 'test_add_??_?', lambda self: None)\n")
    generate(src, tmp_path / "out")
    stub = (tmp_path / "out" / "loops.pyi").read_text()
    __import__("ast").parse(stub)
    assert "def ok(self)" in stub and "??" not in stub


def test_a_shipped_sibling_stub_is_copied_when_writing_elsewhere(tmp_path):
    pkg = tmp_path / "shim"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "_core.py").write_text("import importlib\n_impl = importlib.import_module('json')\n")
    shipped = "class CoreError(Exception): ...\n\ndef run(n: int) -> str: ...\n"
    (pkg / "_core.pyi").write_text(shipped)
    generate(pkg, tmp_path / "out")
    assert (tmp_path / "out" / "shim" / "_core.pyi").read_text() == shipped
