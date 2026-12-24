"""Types a binding does not state come from a hand-written ``.pyi`` beside the extension module, when there is one."""
from __future__ import annotations

from stubpy.compiled.introspect._hand_stub import sibling_annotations, sibling_params

from .fakes import FakeBuiltin, fake_module
from .test_introspect import _render

HAND = '''\
class Holder:
    @property
    def tag(self) -> str: ...
    count: int
    def grow(self, n: int) -> "Holder": ...

def area(points, /) -> float: ...
def opaque() -> list[int]: ...
def secret() -> Mystery: ...
'''


class Holder:
    __slots__ = ("tag", "count")
    grow = FakeBuiltin("grow", "grow(self, n)")


Holder.__module__ = "fakeext"


def _module(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(HAND, encoding="utf-8")
    module = fake_module(Holder=Holder, secret=FakeBuiltin("secret", "secret()"))
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    return module


def test_sibling_annotations(tmp_path):
    found = sibling_annotations(_module(tmp_path))
    assert found["Holder.tag"] == "str" and found["Holder.count"] == "int" and found["area"] == "float"


def test_getset_and_member_types_come_from_the_stub(tmp_path):
    text, _ = _render(_module(tmp_path))
    holder = text.split("class Holder")[1].split("\nclass ")[0]
    assert "def tag(self) -> str: ..." in holder and "def count(self) -> int: ..." in holder


def test_missing_returns_come_from_the_stub(tmp_path):
    text, _ = _render(_module(tmp_path))
    assert "def area(points, /) -> float: ..." in text
    assert "def grow(self, n: int) -> Holder: ..." in text
    assert "def opaque() -> list[int]: ..." in text  # no signature at run time: the stub's is used


def test_names_the_stub_cannot_bind_are_not_used(tmp_path):
    text, _ = _render(_module(tmp_path))
    assert "def secret() -> Mystery" not in text and "def secret()" in text


def test_no_file_means_no_annotations():
    assert sibling_annotations(fake_module()) == {}


class _Hidden(ValueError):
    pass


class Shown(_Hidden):
    pass


_Hidden.__module__ = Shown.__module__ = "fakeext"


def test_bases_come_from_the_stub_when_it_declares_the_class(tmp_path):
    (tmp_path / "fakeext.pyi").write_text("class Shown(ValueError): ...\n", encoding="utf-8")
    module = fake_module(Shown=Shown, _Hidden=_Hidden)
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "class Shown(ValueError)" in text and "class Shown(_Hidden)" not in text


PARAMS = '''\
from typing import overload

class Box:
    def scale(self, factor: float, n: int = ...) -> None: ...

def f(dtype: int) -> int: ...
def g(x: Mystery) -> int: ...
def m(n: int) -> int: ...
@overload
def h(x: int) -> int: ...
@overload
def h(x: str) -> str: ...
def k(z: str) -> None: ...
'''


class Box:
    scale = FakeBuiltin("scale", "scale(self, cnp.dtype factor, int n=2)")


Box.__module__ = "fakeext"


def _params_module(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(PARAMS, encoding="utf-8")
    module = fake_module(
        Box=Box, f=FakeBuiltin("f", "f(cnp.dtype dtype)"), g=FakeBuiltin("g", "g(int x)"), m=FakeBuiltin("m", "m(n) -> cnp.int64"),
        h=FakeBuiltin("h", "h(double x)"), k=FakeBuiltin("k", "k(int a, b)"))
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    return module


def test_sibling_params_skip_overloads(tmp_path):
    found = sibling_params(_params_module(tmp_path))
    assert found["f"] == {"dtype": "int"} and found["Box.scale"] == {"factor": "float", "n": "int"}
    assert "h" not in found


def test_parameter_types_come_from_the_stub(tmp_path):
    text, _ = _render(_params_module(tmp_path))
    assert "def f(dtype: int) -> int: ..." in text and "def m(n: int) -> int: ..." in text and "cnp" not in text


def test_method_parameter_types_come_from_the_stub_and_defaults_from_the_binding(tmp_path):
    text, _ = _render(_params_module(tmp_path))
    assert "def scale(self, factor: float, n: int = 2) -> None: ..." in text


def test_binding_parameter_types_stay_when_the_stub_cannot_supply_one(tmp_path):
    text, _ = _render(_params_module(tmp_path))
    assert "def g(x: int) -> int: ..." in text
    assert "def h(x: float)" in text and "def h(x: float) -> int" not in text  # overloads disagree: no return taken
    assert "def k(a: int, b) -> None: ..." in text


class Clock:
    combine = FakeBuiltin("combine", "combine(self, other)")


Clock.__module__ = "fakeext"


def test_a_type_ignore_on_a_stub_def_is_kept(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(
        "class Clock:\n    def combine(  # type: ignore[override]\n        self, other: int\n    ) -> int: ...\n",
        encoding="utf-8")
    module = fake_module(Clock=Clock)
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "def combine(self, other: int) -> int: ...  # type: ignore[override]" in text


def test_a_none_default_the_stub_type_leaves_out_is_written_as_ellipsis(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(
        "def tune(tol: float = ..., seed: int | None = ...) -> None: ...\n", encoding="utf-8")
    module = fake_module(tune=FakeBuiltin("tune", "tune(tol=None, seed=None)"))
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "def tune(tol: float = ..., seed: int | None = None) -> None: ..." in text


class Span:
    overlaps = FakeBuiltin("overlaps", "overlaps(self, other)")


Span.__module__ = "fakeext"


def test_type_variables_declared_only_in_the_stub_are_declared(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(
        "from typing import Generic, TypeVar\n\n_T = TypeVar('_T', int, float)\n\n"
        "class Span(Generic[_T]):\n    def overlaps(self, other: Span[_T]) -> bool: ...\n", encoding="utf-8")
    module = fake_module(Span=Span)
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert '_T = TypeVar("_T", int, float)' in text and "class Span(Generic[_T]):" in text
    assert "def overlaps(self, other: Span[_T]) -> bool: ..." in text


def test_classes_declared_only_in_the_stub_are_written(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(
        "from collections.abc import Sequence\nfrom typing import Any\n\n"
        "class Core:\n    def __getitem__(self, index: int) -> float: ...\n    def take(self, xs: Sequence[int]) -> None: ...\n"
        "    def __getattr__(self, name: str) -> Any: ...\n\nclass _Hidden: ...\n\n"
        "class Span:\n    def overlaps(self, other: Span) -> bool: ...\n\ndef new() -> Core: ...\n", encoding="utf-8")
    module = fake_module(Span=Span, new=FakeBuiltin("new", "new()"))
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "class Core:\n    def __getitem__(self, index: int) -> float: ...\n" in text
    assert "def __getattr__(self, name: str) -> Any: ..." in text and "def new() -> Core: ..." in text
    assert "_Hidden" not in text and text.count("class Span") == 1
    assert "from collections.abc import Sequence" in text and "def take(self, xs: Sequence[int]) -> None: ..." in text


def test_classes_only_the_stub_declares_keep_their_decorators(tmp_path):
    (tmp_path / "fakeext.pyi").write_text(
        "from typing import TypedDict, type_check_only\n\n@type_check_only\nclass _State(TypedDict):\n    seed: int\n\n"
        "def state() -> _State: ...\n", encoding="utf-8")
    module = fake_module(state=FakeBuiltin("state", "state()"))
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "@type_check_only\nclass _State(TypedDict):\n    seed: int\n" in text and text.count("type_check_only") == 2


def test_a_hand_signature_naming_a_param_spec_imports_nothing_for_it(tmp_path):
    """numba's ``_dispatcher.pyi``: ``*args: _ParamsT.args`` is the stub's own ParamSpec, not a module ``_ParamsT``."""
    (tmp_path / "fakeext.pyi").write_text(
        "from collections.abc import Callable\nfrom typing import Generic, ParamSpec, TypeVar\n\n"
        '_P = ParamSpec("_P")\n_R = TypeVar("_R")\n_F = TypeVar("_F")\n\n'
        "class Holder(Generic[_F]):\n"
        "    def run(self: Holder[Callable[_P, _R]], *args: _P.args, **kwargs: _P.kwargs) -> _R: ...\n",
        encoding="utf-8")
    holder = type("Holder", (), {"__module__": "fakeext", "run": FakeBuiltin("run", "No signature here.")})
    module = fake_module(Holder=holder)
    module.__file__ = str(tmp_path / "fakeext.cp311-win_amd64.pyd")
    text, _ = _render(module)
    assert "*args: _P.args, **kwargs: _P.kwargs" in text
    assert "import _P" not in text and '_P = ParamSpec("_P")' in text
