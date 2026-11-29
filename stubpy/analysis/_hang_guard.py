"""
Guards against a target module that blocks at import: an empty ``sys.stdin`` and a watchdog timer.
"""
from __future__ import annotations

import contextlib
import faulthandler
import io
import os
import sys
import threading
import traceback
from collections.abc import Iterator
from pathlib import Path


def _dump_threads() -> None:
    """Write the stack of every thread with :mod:`traceback`, for interpreters whose faulthandler prints nothing."""
    for ident, frame in sys._current_frames().items():
        sys.stderr.write(f"Thread 0x{ident:x} (most recent call first):\n")
        sys.stderr.writelines(reversed(traceback.format_stack(frame)))


def _timed_out(path: Path, seconds: float) -> None:
    """Report the stuck import and the stack of every thread, then end the process with exit code 2."""
    try:
        sys.stderr.write(
            f"\nstubpy: error: importing {path} did not finish within {seconds:g} s.\n"
            "The module probably blocks at import time: it waits for input, the network or a lock,\n"
            "or loops forever. Stubs already written are kept. Raise or disable the limit with\n"
            "--import-timeout SECONDS (0 disables it) or import_timeout in the config, or skip\n"
            "importing with --no-import.\n\nStack of every thread:\n",
        )
        sys.stderr.flush()
        if sys.implementation.name == "cpython":
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        else:
            _dump_threads()
        sys.stderr.flush()
    finally:
        os._exit(2)


@contextlib.contextmanager
def hang_guard(path: Path, timeout: float) -> Iterator[None]:
    """Run the block with an empty ``sys.stdin`` and, when *timeout* > 0, a watchdog that ends a stuck import.

    Pyodide cannot start threads, so there only ``sys.stdin`` is replaced.

    Parameters
    ----------
    path : Path
        The file being imported, named in the timeout message.
    timeout : float
        Seconds before the watchdog fires; ``0`` disables it.

    Examples
    --------
    >>> with hang_guard(Path("mod.py"), 0):
    ...     sys.stdin.read()
    ''
    """
    timer = None
    if timeout > 0 and sys.platform != "emscripten":
        timer = threading.Timer(timeout, _timed_out, (path, timeout))
        timer.daemon = True
        timer.start()
    stdin = sys.stdin
    sys.stdin = io.StringIO("")
    try:
        yield
    finally:
        sys.stdin = stdin
        if timer is not None:
            timer.cancel()
