"""
Running an external tool (git, mypy, pyright) so that it can never hang stubpy: no stdin, output to temporary files
rather than pipes, and the whole process tree killed when it runs past its timeout.

``subprocess.run(..., capture_output=True, timeout=...)`` is not enough: on timeout it kills only the direct child,
then waits for the output pipes, which a grandchild still holding them (``git.exe`` on Windows starts its own
children) keeps open forever.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finished:
    """A tool's exit code and output (decoded as UTF-8, invalid bytes replaced)."""

    returncode: int
    stdout: str
    stderr: str
    stdout_bytes: bytes


def run_bounded(cmd: list[str], cwd: Path, timeout: float) -> Finished | None:
    """Run *cmd* in *cwd*; ``None`` when it cannot start, *cwd* is gone, or it runs longer than *timeout* seconds.

    Examples
    --------
    >>> import sys
    >>> run_bounded([sys.executable, "-c", "print('hi')"], Path("."), 60).stdout.strip()
    'hi'
    >>> run_bounded([sys.executable, "-c", "print('hi')"], Path("no such folder"), 60) is None
    True
    """
    if not cwd.is_dir():
        return None
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                    creationflags=flags, start_new_session=sys.platform != "win32")
        except (OSError, ValueError):
            return None
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            return None
        out.seek(0)
        err.seek(0)
        raw = out.read()
        return Finished(proc.returncode, raw.decode("utf-8", "replace"), err.read().decode("utf-8", "replace"), raw)


def _kill_tree(proc: subprocess.Popen[bytes]) -> None:
    """Kill *proc* and every process it started."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
        proc.wait(timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass
