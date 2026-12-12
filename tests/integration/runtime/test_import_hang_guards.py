"""Import hang guards: an empty ``sys.stdin`` during imports and the ``import_timeout`` watchdog."""
from __future__ import annotations

import subprocess
import sys

import pytest

from stubpy import Config

no_subprocess = pytest.mark.skipif(sys.platform == "emscripten", reason="Pyodide has no subprocesses")


def _stubpy(*args: str, timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "stubpy", *args], capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL,
    )


@no_subprocess
def test_input_at_import_gets_eof(tmp_path):
    src = tmp_path / "asks.py"
    src.write_text(
        "try:\n    NAME = input('name? ')\nexcept EOFError:\n    NAME = 'nobody'\n"
        "DATA = __import__('sys').stdin.read()\n\ndef hello() -> str:\n    return NAME\n",
    )
    out = tmp_path / "asks.pyi"
    log = tmp_path / "log.txt"
    with log.open("w") as sink:  # stdin stays an open pipe nobody writes to: without the guard, input() blocks
        proc = subprocess.Popen([sys.executable, "-m", "stubpy", "generate", str(src), "-o", str(out), "--no-config"],
                                stdin=subprocess.PIPE, stdout=sink, stderr=subprocess.STDOUT)
        try:
            returncode = proc.wait(timeout=60)
        finally:
            proc.kill()
            proc.stdin.close()
    assert returncode == 0, log.read_text()
    text = out.read_text(encoding="utf-8")
    assert "NAME: str" in text and "def hello() -> str: ..." in text


def test_stdin_is_restored(tmp_path):
    import stubpy

    src = tmp_path / "boom.py"
    src.write_text("input()\n")
    before = sys.stdin
    stubpy.render(str(src), config=Config())
    assert sys.stdin is before


@no_subprocess
def test_stuck_import_exits_2_with_a_stack(tmp_path):
    src = tmp_path / "sleepy.py"
    src.write_text("import time\ntime.sleep(30)\n")
    out = tmp_path / "out"
    proc = _stubpy("generate", str(src), "-o", str(out), "--no-config", "--import-timeout", "1", timeout=25)
    assert proc.returncode == 2
    assert "sleepy.py" in proc.stderr and "did not finish within 1 s" in proc.stderr
    assert "--import-timeout" in proc.stderr and "Thread" in proc.stderr


class TestImportTimeoutOption:
    def test_default(self):
        assert Config().import_timeout == 300.0

    def test_zero_allowed(self):
        assert Config(import_timeout=0).import_timeout == 0.0

    @pytest.mark.parametrize("value", [-1, -0.5])
    def test_negative_rejected(self, value):
        with pytest.raises(ValueError, match="import_timeout"):
            Config(import_timeout=value)

    @pytest.mark.parametrize("value", [True, "5", None])
    def test_non_number_rejected(self, value):
        with pytest.raises(TypeError, match="import_timeout"):
            Config(import_timeout=value)

    def test_from_dict(self):
        assert Config.from_dict({"import-timeout": 5}).import_timeout == 5.0

    def test_minimal_toml_reads_numbers(self):
        from stubpy.config._toml import minimal_toml_parse

        parsed = minimal_toml_parse("[tool.stubpy]\nimport_timeout = 2.5\nother = 3\n")
        assert parsed["tool"]["stubpy"] == {"import_timeout": 2.5, "other": 3}

    def test_cli_flag(self):
        from stubpy.cli.commands import config_from_args
        from stubpy.cli.parser import build_parser

        ns = build_parser().parse_args(["generate", "--no-config", "--import-timeout", "0"])
        assert config_from_args(ns).import_timeout == 0.0


@no_subprocess
def test_isolate_skips_stuck_module_and_goes_on(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "sleepy.py").write_text("import time\ntime.sleep(60)\n\ndef nap(n: int) -> None: ...\n")
    (pkg / "fine.py").write_text("def ok() -> int:\n    return 1\n")
    out = tmp_path / "out"
    proc = _stubpy("generate", str(pkg), "-o", str(out), "--no-config", "--isolate-imports", "--import-timeout", "2",
                   timeout=60)
    assert proc.returncode == 0, proc.stderr
    stubs = {p.name: p.read_text(encoding="utf-8") for p in out.rglob("*.pyi")}
    assert "def nap(n: int) -> None: ..." in stubs["sleepy.pyi"]
    assert "def ok() -> int: ..." in stubs["fine.pyi"]
    assert "isolated probe" in proc.stdout + proc.stderr


class TestIsolateOption:
    def test_default(self):
        assert Config().isolate_imports is False

    @pytest.mark.parametrize("value", [1, "yes", None])
    def test_non_bool_rejected(self, value):
        with pytest.raises(TypeError, match="isolate_imports"):
            Config(isolate_imports=value)

    def test_from_toml(self, tmp_path):
        from stubpy import load_config

        (tmp_path / "pyproject.toml").write_text("[tool.stubpy]\nisolate_imports = true\n")
        assert load_config(tmp_path / "pyproject.toml").isolate_imports is True

    def test_cli_flag(self):
        from stubpy.cli.commands import config_from_args
        from stubpy.cli.parser import build_parser

        parser = build_parser()
        assert config_from_args(parser.parse_args(["generate", "--no-config", "--isolate-imports"])).isolate_imports is True
        assert config_from_args(parser.parse_args(["generate", "--no-config"])).isolate_imports is False
