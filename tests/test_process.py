"""External tools run with no stdin, output to files, and a timeout that kills the whole process tree."""
from __future__ import annotations

import sys
import time

import pytest

from stubpy._process import run_bounded

pytestmark = pytest.mark.skipif(sys.platform == "emscripten", reason="no subprocess on Emscripten")

GRANDCHILD = ("import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)']); "
              "import time; time.sleep(120)")


def test_output_and_exit_code(tmp_path):
    done = run_bounded([sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"],
                       tmp_path, 60)
    assert done is not None and done.returncode == 3 and done.stdout.strip() == "out" and "err" in done.stderr


def test_a_tool_whose_child_keeps_running_is_killed_at_the_timeout(tmp_path):
    started = time.monotonic()
    assert run_bounded([sys.executable, "-c", GRANDCHILD], tmp_path, 2) is None
    assert time.monotonic() - started < 60  # subprocess.run with pipes would wait for the grandchild (120 s)


def test_missing_folder_or_program_gives_none(tmp_path):
    assert run_bounded([sys.executable, "-c", "pass"], tmp_path / "gone", 60) is None
    assert run_bounded(["no-such-program-stubpy"], tmp_path, 60) is None


def test_stdin_is_closed(tmp_path):
    done = run_bounded([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], tmp_path, 60)
    assert done is not None and done.stdout.strip() == "''"
