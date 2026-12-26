"""Members of classes from outside the package, read from installed stubs or source without importing them."""
from __future__ import annotations

import sys
import textwrap

import pytest

from stubpy.resolve.static import external_members


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A folder on ``sys.path`` to install throwaway packages into; *write* adds a file."""
    monkeypatch.syspath_prepend(str(tmp_path))

    def write(rel: str, text: str) -> None:
        file = tmp_path / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(textwrap.dedent(text), encoding="utf-8")
    return write


def test_a_standard_library_class_declares_its_settings():
    assert {"delimiter", "idpattern", "substitute"} <= external_members("string.Template")


def test_ancestors_star_and_relative_imports_are_followed_without_importing(site):
    site("ext_chain/__init__.py", "raise RuntimeError('imported')\nfrom ._models import *\n")
    site("ext_chain/_models.py", """
        from typing import ClassVar
        from ._base import Root as _Root

        class Model(_Root):
            config: ClassVar[dict] = {}
    """)
    site("ext_chain/_base.py", "import string\n\nclass Root(string.Template):\n    def run(self): ...\n")
    found = external_members("ext_chain.Model")
    assert {"config", "run", "delimiter"} <= found
    assert "ext_chain" not in sys.modules


def test_an_installed_stub_package_wins_over_the_source(site):
    site("ext_stubbed/__init__.py", "class Base:\n    source_only = 1\n")
    site("ext_stubbed-stubs/__init__.pyi", "from typing import ClassVar\n\nclass Base:\n    declared: ClassVar[int]\n")
    assert external_members("ext_stubbed.Base") == {"declared"}


def test_an_unreadable_class_has_no_members(site):
    site("ext_empty.py", "Base = type('Base', (), {})\n")
    assert external_members("ext_empty.Base") == frozenset()
    assert external_members("ext_missing_module.Base") == frozenset()
