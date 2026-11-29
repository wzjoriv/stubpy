"""A ``def`` replaced by a ParamSpec descriptor is stubbed as a method with the source signature."""
from __future__ import annotations

import os
import subprocess
import textwrap
from pathlib import Path

import pytest

import stubpy

MYPY = Path(__file__).resolve().parents[2] / ".venvs" / "compare" / "Scripts" / "mypy.exe"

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
    flat = " ".join(text.split())
    assert "def glow( self, radius: float = 2.0, *, color: str = 'white', ) -> R_co: ..." in flat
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
