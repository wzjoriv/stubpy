"""The header imports what the stub writes and nothing else."""
from __future__ import annotations

import stubpy
from stubpy import Config


def test_header_imports_written_names_only(tmp_path):
    package = tmp_path / "hdrpkg"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "mod.py").write_text(
        "import typing\n"
        "from collections import OrderedDict\n"
        "from decimal import Decimal\n\n"
        "def f(x: Decimal) -> typing.Optional[int]:\n"
        "    return OrderedDict() and None\n"
    )
    report = stubpy.generate(str(package), str(tmp_path / "out"), config=Config(imports="none"))
    assert report.ok, report.summary()
    stub = next((tmp_path / "out").rglob("mod.pyi")).read_text()
    assert "from decimal import Decimal" in stub
    assert "OrderedDict" not in stub


def test_a_name_the_stub_redefines_is_not_imported(tmp_path):
    src = tmp_path / "rebound.py"
    src.write_text(
        "from fnmatch import fnmatch\n"
        "old_fnmatch = fnmatch\n\n"
        "def fnmatch(name, pat):\n"
        "    return old_fnmatch(name, pat)\n"
    )
    stub = stubpy.render(src).text
    assert "import fnmatch" not in stub and "old_fnmatch = fnmatch" in stub
