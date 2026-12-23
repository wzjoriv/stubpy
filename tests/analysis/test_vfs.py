"""Tests for stubpy.analysis.vfs: modification times read once per run."""
from __future__ import annotations

import os

from stubpy.analysis import vfs


def test_a_run_reads_each_modification_time_once(tmp_path, monkeypatch):
    path = tmp_path / "mod.py"
    path.write_text("x = 1\n")
    calls = []
    real = os.stat
    monkeypatch.setattr(os, "stat", lambda p, *a, **k: calls.append(p) or real(p, *a, **k))
    with vfs.frozen_mtimes():
        first = vfs.mtime(path)
        os.utime(path, (first + 10, first + 10))
        assert vfs.mtime(path) == first
    assert calls.count(os.fspath(path)) == 1
    assert vfs.mtime(path) == first + 10
