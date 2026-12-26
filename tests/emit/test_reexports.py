"""Tests for stubpy.emit.reexports."""
from __future__ import annotations

import stubpy


def test_the_last_star_binding_a_name_reexports_it(tmp_path):
    pkg = tmp_path / "rxpkg_last_star"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("from .a import *\nfrom .b import *\n")
    (pkg / "a.py").write_text("__all__ = ['Box', 'only_a']\nclass Box: ...\ndef only_a() -> None: ...\n")
    (pkg / "b.py").write_text("__all__ = ['Box']\nclass Box: ...\n")
    lines = stubpy.render(str(pkg / "__init__.py")).text.splitlines()
    assert "from .b import Box as Box" in lines and "from .a import only_a as only_a" in lines


def test_an_ignored_reexport_keeps_its_comment_unless_also_imported_plainly(tmp_path):
    mod = tmp_path / "rx_ignored.py"
    mod.write_text("from typing import TYPE_CHECKING\nfrom os import sep as sep\nif TYPE_CHECKING:\n"
                   "    from os import (  # type: ignore[attr-defined]\n        sep as sep,\n"
                   "        O_TTY_INIT as O_TTY_INIT,\n    )\n")
    lines = stubpy.render(str(mod)).text.splitlines()
    assert "from os import sep as sep" in lines
    assert "from os import O_TTY_INIT as O_TTY_INIT  # type: ignore[attr-defined]" in lines
