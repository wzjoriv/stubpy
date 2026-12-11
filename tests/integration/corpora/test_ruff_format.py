"""Generated stubs are already in ruff's .pyi format: `ruff format --check` changes nothing."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import stubpy
from stubpy import Config

CORPUS = Path(__file__).resolve().parents[3] / "corpora" / "drawlib" / "drawlib"
RUFF = shutil.which("ruff")

pytestmark = pytest.mark.skipif(RUFF is None or sys.platform == "emscripten", reason="needs the ruff executable")


@pytest.mark.parametrize("imports", ["all", "none"])
def test_corpus_stubs_need_no_ruff_formatting(tmp_path, imports):
    stubpy.generate(str(CORPUS), str(tmp_path), config=Config(imports=imports))
    stubs = sorted(str(p) for p in tmp_path.rglob("*.pyi"))
    assert stubs
    done = subprocess.run([RUFF, "format", "--check", "--isolated", *stubs], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
