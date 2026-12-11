"""A ``def`` replaced by a ParamSpec descriptor is stubbed as a method with the source signature."""
from __future__ import annotations

import os
import subprocess
import textwrap
from pathlib import Path

import pytest

import stubpy
from tests.conftest import one_line

MYPY = Path(__file__).resolve().parents[3] / ".venvs" / "compare" / "Scripts" / "mypy.exe"

SOURCE = '''
from __future__ import annotations
from typing import Any, Callable, Concatenate, Generic, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")
R_co = TypeVar("R_co", covariant=True)


class _Preset(Generic[P]):
    def __init__(self, function: Callable[Concatenate[Any, P], object]) -> None:
        self.function = function

    def __get__(self, accessor: PresetAccessor[R], owner: type | None = None) -> Callable[P, R]:
        raise NotImplementedError


class _Plain(Generic[P]):
    def __init__(self, function: Callable[P, object]) -> None:
        self.function = function

    def __get__(self, accessor: object, owner: type | None = None) -> Callable[P, int]:
        raise NotImplementedError


class _Opaque:
    def __init__(self, function: Callable[..., object]) -> None:
        self.function = function

    def __get__(self, accessor: object, owner: type | None = None) -> Callable[..., int]:
        raise NotImplementedError


def _preset(function: Callable[Concatenate[Any, P], object]) -> _Preset[P]:
    return _Preset(function)


class PresetAccessor(Generic[R_co]):
    pass


class _EffectNames(PresetAccessor[R_co]):
    @_preset
    def glow(self, radius: float = 2.0, *, color: str = "white") -> object: ...

    @_Plain
    def count(n: int, /) -> object: ...

    @_Opaque
    def blur(self) -> object: ...


class Effects(_EffectNames[R_co]):
    pass


class TextEffects(_EffectNames["Text"]):
    pass


class Text:
    pass
'''

USAGE = '''
from effects import Effects, TextEffects
reveal_type(TextEffects().glow(1.0))
reveal_type(Effects[int]().glow(color="red"))
reveal_type(Effects[int]().count(3))
TextEffects().glow(bogus=1)
'''


@pytest.fixture
def stub(tmp_path):
    (tmp_path / "effects.py").write_text(textwrap.dedent(SOURCE), encoding="utf-8")
    stubpy.generate(str(tmp_path / "effects.py"), str(tmp_path / "out"))
    return tmp_path / "out" / "effects.pyi"


def test_preset_methods_keep_the_source_signature(stub):
    text = stub.read_text(encoding="utf-8")
    flat = one_line(text)
    assert 'def glow(self, radius: float = 2.0, *, color: str = "white") -> R_co: ...' in flat
    assert "def count(self, n: int, /) -> int: ..." in flat
    assert "blur: _Opaque" in flat
    assert "class TextEffects(_EffectNames[Text]):" in text


@pytest.mark.skipif(not MYPY.is_file(), reason="mypy of the compare venv not present")
def test_preset_methods_bind_the_accessor_type(stub):
    (stub.parent / "use.py").write_text(USAGE, encoding="utf-8")
    run = subprocess.run([str(MYPY), "--no-incremental", "--cache-dir", os.devnull, "use.py", "effects.pyi"],
                         cwd=stub.parent, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert 'Revealed type is "effects.Text"' in run.stdout
    assert run.stdout.count('Revealed type is "int"') == 2
    assert 'Unexpected keyword argument "bogus"' in run.stdout and "Found 1 error" in run.stdout


TARGETS = '''
from __future__ import annotations


def fire(element: object, intensity: float = 1.0, *, color: str = "orange") -> None: ...


def bob(element: object, t: float, height: float = 4.0) -> None: ...
'''

ACCESSORS = '''
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Callable, Concatenate, Generic, ParamSpec, TypeVar

if TYPE_CHECKING:
    from . import _effects

P = ParamSpec("P")
R = TypeVar("R")
R_co = TypeVar("R_co", covariant=True)


class _Preset(Generic[P]):
    def __init__(self, function: Callable[Concatenate[Any, P], object]) -> None: ...

    def __get__(self, accessor: "PresetAccessor[R]", owner: type | None = None) -> Callable[P, R]: ...


class _Behavior(Generic[P]):
    def __init__(self, function: Callable[Concatenate[Any, float, P], object]) -> None: ...

    def __get__(self, accessor: "PresetAccessor[R]", owner: type | None = None) -> Callable[P, R]: ...


def _preset(function: Callable[Concatenate[Any, P], object]) -> _Preset[P]:
    return _Preset(function)


def _behavior(function: Callable[Concatenate[Any, float, P], object]) -> _Behavior[P]:
    return _Behavior(function)


class PresetAccessor(Generic[R_co]):
    pass


class _EffectNames(PresetAccessor[R_co]):
    if TYPE_CHECKING:
        fire = _preset(_effects.fire)
        bob = _behavior(_effects.bob)


class TextEffects(_EffectNames["Text"]):
    pass


class Text:
    pass
'''

ASSIGNED_USAGE = '''
from fx.accessors import TextEffects
reveal_type(TextEffects().fire())
reveal_type(TextEffects().bob(2.0))
TextEffects().fire(colour="red")
'''


@pytest.fixture(params=["all", "none"])
def assigned(tmp_path, request):
    package = tmp_path / "fx"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "_effects.py").write_text(TARGETS, encoding="utf-8")
    (package / "accessors.py").write_text(ACCESSORS, encoding="utf-8")
    stubpy.generate(str(package), str(tmp_path / "out"), config=stubpy.Config(imports=request.param))
    return tmp_path / "out" / "fx" / "accessors.pyi"


def test_preset_assignments_take_the_target_signature(assigned):
    flat = one_line(assigned.read_text(encoding="utf-8"))
    assert 'def fire(self, intensity: float = 1.0, *, color: str = "orange") -> R_co: ...' in flat
    assert "def bob(self, height: float = 4.0) -> R_co: ..." in flat


@pytest.mark.skipif(not MYPY.is_file(), reason="mypy of the compare venv not present")
def test_preset_assignments_bind_the_accessor_type(assigned):
    root = assigned.parent.parent
    (root / "use.py").write_text(ASSIGNED_USAGE, encoding="utf-8")
    run = subprocess.run([str(MYPY), "--no-incremental", "--cache-dir", os.devnull, "use.py"], cwd=root,
                         stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert run.stdout.count('Revealed type is "fx.accessors.Text"') == 2, run.stdout
    assert 'Unexpected keyword argument "colour"' in run.stdout and "Found 1 error" in run.stdout
