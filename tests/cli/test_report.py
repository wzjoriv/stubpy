"""What runs print: labels, summaries with skipped modules, and the next step after a stale check or a failure."""
from __future__ import annotations

from stubpy.cli import main


def test_ignored_file_is_counted_as_skipped(tmp_path, capsys):
    src = tmp_path / "ign.py"
    src.write_text("# stubpy: ignore\nX = 1\n")
    assert main(["--no-config", str(src)]) == 0
    assert "Generated 0 stubs, 0 failed, 1 skipped (# stubpy: ignore)." in capsys.readouterr().out


def test_check_skips_are_not_counted_as_checked(tmp_path, capsys):
    (tmp_path / "ign.py").write_text("# stubpy: ignore\nX = 1\n")
    (tmp_path / "ok.py").write_text("X: int = 1\n")
    assert main(["--no-config", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["check", "--no-config", str(tmp_path)]) == 0
    assert "Checked 1 stub: 0 stale, 0 failed, 1 skipped (# stubpy: ignore)." in capsys.readouterr().out


def test_missing_stub_is_missing_and_says_how_to_fix(tmp_path, capsys):
    src = tmp_path / "m.py"
    src.write_text("X: int = 1\n")
    assert main(["check", "--no-config", str(src)]) == 1
    out = capsys.readouterr().out
    assert "missing " in out and "stale " not in out
    assert "Checked 1 stub: 0 stale, 1 missing, 0 failed." in out
    assert "Run 'stubpy generate' with the same arguments to update them; add --diff" in out


def test_stale_stub_hint_without_diff_hint_under_diff(tmp_path, capsys):
    src = tmp_path / "m.py"
    src.write_text("X: int = 1\n")
    (tmp_path / "m.pyi").write_text("X: str\n")
    assert main(["check", "--no-config", "--diff", str(src)]) == 1
    out = capsys.readouterr().out
    assert "stale " in out and "Checked 1 stub: 1 stale, 0 failed." in out
    assert "update them\n" in out and "add --diff" not in out


def test_failed_label_is_lower_case(tmp_path, capsys):
    src = tmp_path / "bad.py"
    src.write_text("def (:\n")
    assert main(["--no-config", str(src)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("failed ") and "FAILED" not in err


def test_strict_warning_is_failed_strict(tmp_path, capsys):
    src = tmp_path / "bad.py"
    src.write_text("import not_installed_pkg_xyz\nX: int = 1\n")
    assert main(["--no-config", "--strict", str(src)]) == 1
    assert capsys.readouterr().err.startswith("failed (strict) ")


def test_import_failure_names_the_way_out(tmp_path, capsys):
    src = tmp_path / "bad.py"
    src.write_text("import not_installed_pkg_xyz\nX: int = 1\n")
    assert main(["--no-config", str(src)]) == 0
    err = capsys.readouterr().err
    assert err.startswith("warning ") and "--no-import" in err


def test_merge_error_says_the_stub_was_left_untouched(tmp_path, capsys):
    src = tmp_path / "mrg.py"
    src.write_text("X: int = 1\n")
    stub = tmp_path / "mrg.pyi"
    stub.write_text("# stubpy: generated begin\nX: int\n# stubpy: manual end\n")
    assert main(["--no-config", str(src)]) == 1
    err = capsys.readouterr().err
    assert "left untouched" in err and "--no-incremental" in err and "mrg.pyi:" not in err
    assert stub.read_text() == "# stubpy: generated begin\nX: int\n# stubpy: manual end\n"
