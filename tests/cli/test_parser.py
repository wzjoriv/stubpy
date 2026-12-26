"""The ``stubpy`` parser: option groups, ``--x/--no-x`` pairs, ``--merge``, short errors and typos."""
from __future__ import annotations

import pytest

from stubpy.cli import main
from stubpy.cli._argparse import command_typo
from stubpy.cli.commands import config_from_args
from stubpy.cli.parser import COMMANDS, build_parser

PAIRS = {
    "include-private": "include_private", "keep-used-private": "keep_used_private", "isolate-imports": "isolate_imports", "cache": "cache", "typecheck": "typecheck",
    "prune": "prune", "strict": "strict", "include-docstrings": "include_docstrings", "infer-types": "infer_types",
    "verbose": "verbose", "array-metadata": "array_metadata", "stub-package": "stub_package",
    "respect-all": "respect_all", "forward-kwargs": "forward_kwargs", "forward-args": "forward_args",
    "forward-docs": "forward_docs", "types-from-base": "types_from_base",
}


def _cfg(*argv):
    return config_from_args(build_parser().parse_args(["generate", "--no-config", *argv]))


@pytest.mark.parametrize("flag, field", PAIRS.items())
def test_every_bool_has_a_pair(flag, field):
    assert getattr(_cfg(f"--{flag}"), field) is True
    assert getattr(_cfg(f"--no-{flag}"), field) is False


def test_no_flag_undoes_the_config_file(tmp_path):
    (tmp_path / "stubpy.toml").write_text("include_private = true\nstrict = true\n")
    args = build_parser().parse_args(["generate", str(tmp_path), "--no-include-private"])
    cfg = config_from_args(args)
    assert cfg.include_private is False and cfg.strict is True


def test_forward_docs_limit():
    assert _cfg("--forward-docs-limit", "3").forward_docs_limit == 3
    assert _cfg().forward_docs_limit == 15


def test_short_verbose():
    assert _cfg("-v").verbose is True


@pytest.mark.parametrize("argv, expected", [
    (["--merge", "always"], "always"), (["--merge", "auto"], "auto"), (["--merge", "never"], "never"), ([], "auto"),
])
def test_merge(argv, expected):
    assert _cfg(*argv).merge == expected


def test_merge_does_not_take_the_next_target():
    args = build_parser().parse_args(["generate", "--merge=always", "mod.py"])
    assert args.merge == "always" and args.targets == ["mod.py"]


def test_cache_dir():
    assert _cfg("--cache-dir", "cachehere").cache_dir == "cachehere"


def test_config_file(tmp_path):
    file = tmp_path / "ci.toml"
    file.write_text('union_style = "legacy"\n')
    assert _cfg_with_file(file).union_style.value == "legacy"


def _cfg_with_file(file):
    return config_from_args(build_parser().parse_args(["generate", "--config", str(file)]))


def test_config_and_no_config_conflict(tmp_path, capsys):
    file = tmp_path / "ci.toml"
    file.write_text("")
    assert main(["--config", str(file), "--no-config", str(tmp_path)]) == 2
    assert "cannot be used together" in capsys.readouterr().err


def test_missing_config_file(tmp_path, capsys):
    assert main(["--config", str(tmp_path / "nope.toml"), str(tmp_path)]) == 2
    assert "config file not found" in capsys.readouterr().err


def test_old_target_python_warns(capsys):
    assert _cfg("--target-python", "3.9").target_python == "3.9"
    assert "older than 3.10" in capsys.readouterr().err


def test_supported_target_python_is_quiet(capsys):
    _cfg("--target-python", "3.12")
    assert capsys.readouterr().err == ""


def test_help_is_grouped(capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["generate", "--help"])
    out = capsys.readouterr().out
    for title in ("imports:", "stub content:", "output:", "selection:", "checks:", "config and reporting:"):
        assert title in out


def test_render_help_hides_file_only_flags(capsys):
    with pytest.raises(SystemExit):
        build_parser().parse_args(["render", "--help"])
    out = capsys.readouterr().out
    for flag in ("--prune", "--stub-package", "--cache", "--merge", "--show-excluded", "--typecheck"):
        assert flag not in out
    assert "--include-private" in out


def test_render_still_accepts_file_only_flags():
    assert build_parser().parse_args(["render", "m.py", "--prune"]).prune is True


def test_bad_choice_prints_one_line_and_a_pointer(capsys):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["generate", "--union-style", "foo"])
    err = capsys.readouterr().err
    assert exc.value.code == 2
    assert "usage:" not in err and "invalid choice" in err and "see 'stubpy generate --help'" in err


class TestTypo:
    def test_close_word_is_a_typo(self):
        assert command_typo("chek", COMMANDS) == "check"
        assert command_typo("rendr", COMMANDS) == "render"

    def test_main_suggests_the_command(self, capsys):
        assert main(["chek", "x.py"]) == 2
        assert "did you mean 'check'?" in capsys.readouterr().err

    def test_existing_path_is_not_a_typo(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "chek").mkdir()
        assert command_typo("chek", COMMANDS) is None

    def test_importable_module_is_not_a_typo(self, monkeypatch):
        monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
        assert command_typo("chekk", COMMANDS) is None

    @pytest.mark.parametrize("word", ["check", "mod.py", "--strict", "json", "xyz"])
    def test_other_words(self, word):
        assert command_typo(word, COMMANDS) is None


def _all_parsers(parser):
    yield parser
    for action in parser._actions:
        for sub in getattr(action, "choices", None) or {}:
            child = action.choices[sub] if isinstance(action.choices, dict) else None
            if child is not None:
                yield from _all_parsers(child)


def test_no_parser_takes_abbreviated_flags():
    assert all(p.allow_abbrev is False for p in _all_parsers(build_parser()))


@pytest.mark.parametrize("argv, new, version", [
    (["--isolate"], "--isolate-imports", "1.21.0"), (["--output"], "--output-dir", "1.21.0"),
    (["--incremental"], "--merge", "1.21.0"), (["--no-incremental"], "--merge", "1.21.0"),
    (["--resolve-kwargs"], "--forward-kwargs", "1.28.0"), (["--no-resolve-kwargs"], "--forward-kwargs", "1.28.0"),
    (["--no-resolve-args"], "--forward-args", "1.28.0"), (["--no-forwarded-docs"], "--forward-docs", "1.28.0"),
    (["--forwarded-docs-limit", "3"], "--forward-docs-limit", "1.28.0"),
    (["--no-inherit-types"], "--types-from-base", "1.28.0"),
])
def test_removed_flags_say_what_replaced_them(argv, new, version, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["generate", "--no-config", *argv])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert f"was renamed to {new!r} in {version}" in err


def test_removed_config_keys_say_what_replaced_them(tmp_path, capsys):
    (tmp_path / "stubpy.toml").write_text('inherit_types = false\n')
    (tmp_path / "m.py").write_text("x = 1\n")
    assert main([str(tmp_path / "m.py"), "-o", str(tmp_path / "out")]) == 2
    assert "'inherit_types' was renamed to 'types_from_base' in 1.28.0" in capsys.readouterr().err


def test_imports_list_in_the_config_file_names_allow_imports(tmp_path, capsys):
    (tmp_path / "stubpy.toml").write_text('imports = ["json"]\n')
    (tmp_path / "m.py").write_text("x = 1\n")
    assert main([str(tmp_path / "m.py"), "-o", str(tmp_path / "out")]) == 2
    assert "'imports = [...]' was renamed to 'allow_imports' in 1.28.0" in capsys.readouterr().err


def test_allow_import_adds_to_the_config_list(tmp_path):
    (tmp_path / "stubpy.toml").write_text('allow_imports = ["a"]\n')
    args = build_parser().parse_args(["generate", str(tmp_path), "--allow-import", "b"])
    assert config_from_args(args).allow_imports == ("a", "b")


def test_removed_alias_style_value(capsys):
    with pytest.raises(SystemExit):
        main(["generate", "--alias-style", "compatible"])
    assert "'compatible' was renamed to 'legacy' in 1.21.0" in capsys.readouterr().err


def test_unknown_flag_points_at_the_subcommand_help(capsys):
    with pytest.raises(SystemExit):
        main(["check", "--dry-run"])
    err = capsys.readouterr().err
    assert "unrecognized arguments: --dry-run" in err and "see 'stubpy check --help'" in err


def test_merge_help_states_each_mode(capsys):
    with pytest.raises(SystemExit):
        main(["generate", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "always: also wrap new stubs in a generated region" in text
    assert "never: overwrite every stub" in text


def test_overridden_final():
    assert _cfg("--overridden-final", "keep").overridden_final.value == "keep"
    assert _cfg().overridden_final.value == "drop"
