"""
Aliases from private modules are inlined; public and exported ones keep their names.
"""
from __future__ import annotations

import sys

import pytest

import stubpy
from stubpy.emit.annotations.private_aliases import inline_private_aliases, is_private_module
from stubpy.state.context import StubContext
from tests.conftest import flatten, one_line, write_tree

FILES = {
    "pkg/__init__.py": "",
    "pkg/_hidden.py": "Mode = bool | str\nPair = tuple[int, int]\n",
    "pkg/_shared.py": "__all__ = ['Exported']\nExported = int | bytes\n",
    "pkg/kinds.py": "Public = int | str\n",
    "pkg/api.py": """
        from . import _hidden as _h
        from ._hidden import Pair
        from ._shared import Exported
        from .kinds import Public

        LEVEL: _h.Mode = True


        def run(mode: _h.Mode = True, pair: Pair | None = None, pub: Public = 1, ex: Exported = 1) -> None:
            pass


        class Holder:
            mode: _h.Mode = True

            def __init__(self, flag: _h.Mode = False) -> None:
                self.flag: _h.Mode = flag
    """,
}


def test_private_aliases_are_inlined(tmp_path):
    write_tree(tmp_path, FILES)
    stub = flatten(stubpy.render(str(tmp_path / "pkg" / "api.py")).text)
    assert "mode: bool | str = True" in stub
    assert "pair: tuple[int, int] | None = None" in stub
    assert "pub: Public = 1" in stub and "from .kinds import Public" in stub
    assert "ex: Exported = 1" in stub and "from ._shared import Exported" in stub
    assert "LEVEL: bool | str" in stub
    assert "    mode: bool | str" in stub and "    flag: bool | str" in stub
    assert "_hidden" not in stub


def test_helpers():
    assert is_private_module("pkg._hidden") and is_private_module("_pkg.mod")
    assert not is_private_module("pkg.kinds") and not is_private_module("__main__")
    assert inline_private_aliases("int | None", {}, StubContext()) == "int | None"


def test_an_alias_whose_value_names_itself_is_not_inlined_forever(tmp_path):
    write_tree(tmp_path, {
        "pkg/__init__.py": "",
        "pkg/_loop.py": "from typing import Union\nLoop = Union['Loop', int]\n",
        "pkg/walk.py": "from ._loop import Loop\n\n\ndef walk(node: Loop) -> None:\n    pass\n",
    })
    stub = stubpy.render(str(tmp_path / "pkg" / "walk.py")).text
    assert "def walk(node: Loop | int) -> None: ..." in stub and "from ._loop import Loop" in stub


INSIDE = {
    "pkg/__init__.py": "",
    "pkg/_w/__init__.py": "",
    "pkg/_w/structure.py": """
        from collections.abc import Sequence
        from typing import Any, TypeAlias, Union

        Stage = tuple[Any, ...]
        Chain = Sequence[Stage]
        Joint: TypeAlias = tuple[float, float]
        Span = Union[int, slice]
    """,
    "pkg/_w/_inner.py": "Hidden = int | bytes\n",
    "pkg/_w/lut.py": """
        from ._inner import Hidden
        from .structure import Chain, Joint, Span


        def encode(chain: Chain, at: Joint, span: Span = 0, raw: Hidden = 0) -> Chain | None:
            pass
    """,
    "pkg/api.py": "from ._w.structure import Chain\n\n\ndef run(chain: Chain) -> None:\n    pass\n",
}


def test_a_private_package_keeps_its_aliases_for_its_own_modules(tmp_path):
    write_tree(tmp_path, INSIDE)
    stub = one_line(stubpy.render(str(tmp_path / "pkg" / "_w" / "lut.py")).text)
    assert "from .structure import Chain, Joint, Span" in stub
    assert "def encode(chain: Chain, at: Joint, span: Span = 0, raw: int | bytes = 0) -> Chain | None: ..." in stub
    outside = flatten(stubpy.render(str(tmp_path / "pkg" / "api.py")).text)
    assert "def run(chain: Sequence[tuple[Any, ...]]) -> None: ..." in outside


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 type statements need Python 3.12")
def test_a_private_package_keeps_its_type_statements(tmp_path):
    write_tree(tmp_path, {
        "pkg/__init__.py": "",
        "pkg/_w/__init__.py": "",
        "pkg/_w/structure.py": "from collections.abc import Sequence\n\ntype Chain = Sequence[tuple[int, ...]]\n",
        "pkg/_w/lut.py": "from .structure import Chain\n\n\ndef encode(chain: Chain) -> Chain:\n    return chain\n",
    })
    stub = one_line(stubpy.render(str(tmp_path / "pkg" / "_w" / "lut.py")).text)
    assert "from .structure import Chain" in stub and "def encode(chain: Chain) -> Chain: ..." in stub
