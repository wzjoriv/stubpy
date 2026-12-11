"""Names written only in receiver annotations keep their imports."""
from __future__ import annotations

from pathlib import Path

import pytest

import stubpy
from stubpy import Config

MODULE = Path(__file__).resolve().parents[3] / "corpora" / "drawlib" / "drawlib" / "receivers.py"


@pytest.mark.parametrize("imports", ["all", "none"])
def test_receiver_names_stay_bound(tmp_path, imports):
    report = stubpy.generate(str(MODULE.parent), str(tmp_path), config=Config(imports=imports))
    assert report.ok, report.summary()
    stub = (tmp_path / "drawlib" / "receivers.pyi").read_text(encoding="utf-8")
    assert "Incomplete" not in stub
    assert "def draw(self: Drawer, n: int) -> None: ..." in stub
    assert "def first(self: Box[Optional[_T]], key: int) -> int: ..." in stub
