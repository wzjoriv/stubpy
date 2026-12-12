"""The renamed flags (--output-dir, --merge, --isolate-imports, --alias-style legacy) and their deprecated spellings."""
import pytest

from stubpy.cli import main
from stubpy.cli.commands import config_from_args
from stubpy.cli.parser import build_parser

REMOVED = "will be removed in stubpy 1.23.0"


def _cfg(*argv):
    return config_from_args(build_parser().parse_args(["generate", "--no-config", *argv]))


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "mod.py"
    path.write_text("def f(x: int) -> str: ...\n")
    return path


def test_output_dir_flag(src, tmp_path, capsys):
    assert main([str(src), "--no-config", "--output-dir", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "mod.pyi").is_file()
    assert "warning" not in capsys.readouterr().err


def test_output_flag_warns_and_works(src, tmp_path, capsys):
    assert main([str(src), "--no-config", "--output", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "mod.pyi").is_file()
    assert f"stubpy: warning: --output is deprecated and {REMOVED}; use --output-dir" in capsys.readouterr().err


def test_output_and_output_dir_is_an_error(src, tmp_path, capsys):
    assert main([str(src), "--no-config", "--output", "a", "--output-dir", "b"]) == 2
    assert "--output and --output-dir cannot both be given" in capsys.readouterr().err


def test_isolate_imports_flag(capsys):
    assert _cfg("--isolate-imports").isolate_imports is True
    assert _cfg("--no-isolate-imports").isolate_imports is False
    assert "warning" not in capsys.readouterr().err


@pytest.mark.parametrize("flag, value", [("--isolate", True), ("--no-isolate", False)])
def test_isolate_flag_warns_and_works(flag, value, capsys):
    assert _cfg(flag).isolate_imports is value
    new = "--isolate-imports" if value else "--no-isolate-imports"
    assert f"stubpy: warning: {flag} is deprecated and {REMOVED}; use {new}" in capsys.readouterr().err


def test_isolate_and_isolate_imports_is_an_error():
    with pytest.raises(ValueError, match="--isolate and --isolate-imports cannot both be given"):
        _cfg("--isolate", "--isolate-imports")


@pytest.mark.parametrize("flag, value", [("always", "always"), ("never", "never"), ("auto", "auto")])
def test_merge_flag(flag, value, capsys):
    assert _cfg("--merge", flag).merge == value
    assert "warning" not in capsys.readouterr().err


@pytest.mark.parametrize("flag, value", [("--incremental", "always"), ("--incremental=auto", "auto"),
                                         ("--no-incremental", "never")])
def test_incremental_flag_warns_and_works(flag, value, capsys):
    assert _cfg(flag).merge == value
    err = capsys.readouterr().err
    assert f"stubpy: warning: {flag} is deprecated and {REMOVED}; use --merge {value}" in err


def test_incremental_and_merge_is_an_error():
    with pytest.raises(ValueError, match="--incremental and --merge cannot both be given"):
        _cfg("--incremental", "--merge", "never")


def test_alias_style_legacy(capsys):
    assert _cfg("--alias-style", "legacy").alias_style == "legacy"
    assert "warning" not in capsys.readouterr().err


def test_alias_style_compatible_warns_and_works(capsys):
    assert _cfg("--alias-style", "compatible").alias_style == "legacy"
    err = capsys.readouterr().err
    assert f"stubpy: warning: --alias-style compatible is deprecated and {REMOVED}; use --alias-style legacy" in err


def test_deprecated_config_keys_print_one_line_warnings(tmp_path, capsys):
    (tmp_path / "stubpy.toml").write_text("incremental = false\nisolate = true\n")
    cfg = config_from_args(build_parser().parse_args(["generate", str(tmp_path)]))
    assert cfg.merge == "never" and cfg.isolate_imports is True
    err = capsys.readouterr().err
    assert f"stubpy: warning: 'incremental' is deprecated and {REMOVED}; use 'merge'" in err
    assert f"stubpy: warning: 'isolate' is deprecated and {REMOVED}; use 'isolate_imports'" in err


def test_deprecated_flags_are_hidden_from_help(capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["generate", "--help"])
    out = capsys.readouterr().out
    for old in ("--incremental", "--no-incremental", "--isolate ", "--output ", "compatible"):
        assert old not in out
    for new in ("--merge", "--isolate-imports", "--output-dir"):
        assert new in out
