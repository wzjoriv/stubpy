"""The ``stubpy docstrings`` parser: per-action help and an optional STUB."""
from __future__ import annotations

import pytest

from stubpy.cli.parser import build_parser


@pytest.mark.parametrize("action", ["list", "sync", "check", "verify"])
def test_each_action_has_its_own_help(action, capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["docstrings", action, "--help"])
    out = capsys.readouterr().out
    assert out.startswith(f"usage: stubpy docstrings {action}") and "[STUB ...]" in out


def test_stub_is_optional(capsys):
    args = build_parser().parse_args(["docstrings", "sync", "-m", "mypkg"])
    assert args.action == "sync" and args.stubs == [] and args.modules == ["mypkg"]


def test_missing_action_does_not_call_stub_required(capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["docstrings"])
    err = capsys.readouterr().err
    assert "STUB" not in err and "{list,sync,check,verify}" in err
