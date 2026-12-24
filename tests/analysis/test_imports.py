"""Tests for stubpy.analysis.imports."""
from __future__ import annotations

from stubpy.analysis.imports import scan_import_statements


class TestScanImportStatements:
    def test_from_import(self):
        src = "from typing import Optional"
        result = scan_import_statements(src)
        assert result["Optional"] == "from typing import Optional"

    def test_from_import_as(self):
        src = "from typing import Optional as Opt"
        result = scan_import_statements(src)
        assert result["Opt"] == "from typing import Optional as Opt"

    def test_plain_import(self):
        src = "import os"
        result = scan_import_statements(src)
        assert result["os"] == "import os"

    def test_plain_import_dotted(self):
        src = "import os.path"
        result = scan_import_statements(src)
        assert result["os"] == "import os.path" and "path" not in result

    def test_from_package(self):
        src = "from demo import types"
        result = scan_import_statements(src)
        assert result["types"] == "from demo import types"

    def test_multiple_imports(self):
        src = (
            "from typing import Optional, List\n"
            "from demo import types\n"
            "import sys\n"
        )
        result = scan_import_statements(src)
        assert "Optional" in result
        assert "List"     in result
        assert "types"    in result
        assert "sys"      in result

    def test_from_import_multiple_names(self):
        src = "from typing import Optional, List, Dict"
        result = scan_import_statements(src)
        assert result["Optional"] == "from typing import Optional"
        assert result["List"]     == "from typing import List"
        assert result["Dict"]     == "from typing import Dict"

    def test_invalid_syntax_returns_empty(self):
        src = "this is not valid python !!!"
        result = scan_import_statements(src)
        assert result == {}

    def test_empty_source(self):
        result = scan_import_statements("")
        assert result == {}

    def test_from_local_module(self):
        src = "from demo.element import Element"
        result = scan_import_statements(src)
        assert result["Element"] == "from demo.element import Element"


class TestStarImport:
    """from module import * is recorded under the '*' key."""

    def test_star_import_key(self):
        result = scan_import_statements("from os.path import *\n")
        assert "*" in result
        assert result["*"] == "from os.path import *"

    def test_star_import_with_other_imports(self):
        source = "from os.path import *\nimport sys\n"
        result = scan_import_statements(source)
        assert "*" in result
        assert "sys" in result

    def test_regular_import_not_tagged_as_star(self):
        result = scan_import_statements("from os import path\n")
        assert "*" not in result
        assert "path" in result

    def test_star_and_named_same_module(self):
        source = "from typing import Optional\nfrom os.path import *\n"
        result = scan_import_statements(source)
        assert "Optional" in result
        assert "*" in result


def test_typing_candidates_cover_typing_all():
    import typing as _t

    from stubpy._constants import TYPING_CANDIDATES
    assert set(_t.__all__) <= TYPING_CANDIDATES


def test_plain_imports_key_by_the_name_they_bind():
    result = scan_import_statements("import unittest\nimport twisted.trial.unittest\nimport twisted.internet")
    assert result["unittest"] == "import unittest"
    assert result["twisted"].split("\n") == ["import twisted.trial.unittest", "import twisted.internet"]


def test_an_import_error_fallback_import_of_a_found_name_is_not_scanned():
    source = ("try:\n    from functools import cached_property as cp\n"
              "except ImportError:\n    from never_installed_backport import cached_property as cp\n")
    assert scan_import_statements(source) == {"cp": "from functools import cached_property as cp"}
