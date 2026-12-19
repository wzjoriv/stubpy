"""Flags deprecated in 1.28.0: each old spelling prints one warning and sets the current option."""
from __future__ import annotations

import re
import warnings

import pytest

from stubpy.cli import main
from stubpy.cli.commands import config_from_args
from stubpy.cli.parser import build_parser

FLAGS = [
    (["--no-resolve-kwargs"], "--no-forward-kwargs", "forward_kwargs", False),
    (["--resolve-kwargs"], "--forward-kwargs", "forward_kwargs", True),
    (["--no-resolve-args"], "--no-forward-args", "forward_args", False),
    (["--resolve-args"], "--forward-args", "forward_args", True),
    (["--no-forwarded-docs"], "--no-forward-docs", "forward_docs", False),
    (["--forwarded-docs"], "--forward-docs", "forward_docs", True),
    (["--forwarded-docs-limit", "3"], "--forward-docs-limit", "forward_docs_limit", 3),
    (["--no-inherit-types"], "--no-types-from-base", "types_from_base", False),
    (["--inherit-types"], "--types-from-base", "types_from_base", True),
]

NEW_FLAGS = [
    (["--no-forward-kwargs"], "forward_kwargs", False),
    (["--no-forward-args"], "forward_args", False),
    (["--no-forward-docs"], "forward_docs", False),
    (["--forward-docs-limit", "4"], "forward_docs_limit", 4),
    (["--no-types-from-base"], "types_from_base", False),
    (["--allow-import", "mypkg"], "allow_imports", ("mypkg",)),
]


def _cfg(*argv: str):
    return config_from_args(build_parser().parse_args(["generate", "--no-config", *argv]))


@pytest.mark.parametrize("argv, new, field, value", FLAGS)
def test_old_flag_warns_and_works(argv, new, field, value):
    with pytest.warns(DeprecationWarning, match=re.escape(f"'{argv[0]}' is deprecated, use '{new}'; it will be removed in 1.30.0")):
        cfg = _cfg(*argv)
    assert getattr(cfg, field) == value


@pytest.mark.parametrize("argv, field, value", NEW_FLAGS)
def test_new_flag_is_silent(argv, field, value):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        assert getattr(_cfg(*argv), field) == value


def test_old_flags_are_hidden_from_help(capsys):
    with pytest.raises(SystemExit):
        main(["generate", "--help"])
    out = capsys.readouterr().out
    assert "--forward-kwargs" in out and "--types-from-base" in out
    assert "resolve-kwargs" not in out and "inherit-types" not in out and "forwarded-docs" not in out


def test_main_prints_flag_warning(tmp_path, capsys):
    (tmp_path / "m.py").write_text("def f(**kwargs): ...\n")
    assert main([str(tmp_path / "m.py"), "--no-config", "--no-resolve-kwargs", "-o", str(tmp_path / "out")]) == 0
    err = capsys.readouterr().err
    assert ("stubpy: warning: '--no-resolve-kwargs' is deprecated, use '--no-forward-kwargs'; "
            "it will be removed in 1.30.0") in err


def test_main_prints_config_key_warning(tmp_path, capsys):
    (tmp_path / "stubpy.toml").write_text('inherit_types = false\nimports = ["json"]\n')
    (tmp_path / "m.py").write_text("x = 1\n")
    assert main([str(tmp_path / "m.py"), "-o", str(tmp_path / "out")]) == 0
    err = capsys.readouterr().err
    assert "stubpy: warning: 'inherit_types' is deprecated, use 'types_from_base'" in err
    assert "stubpy: warning: 'imports = [...]' is deprecated, use 'allow_imports'" in err


def test_allow_import_adds_to_the_config_list(tmp_path):
    (tmp_path / "stubpy.toml").write_text('allow_imports = ["a"]\n')
    args = build_parser().parse_args(["generate", str(tmp_path), "--allow-import", "b"])
    assert config_from_args(args).allow_imports == ("a", "b")
