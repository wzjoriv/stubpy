"""
Probe a target import in a child process, so a module that hangs at import is skipped instead of ending the run.
"""
from __future__ import annotations

import base64
import os
import pickle
import subprocess
import sys
from pathlib import Path
from typing import Any

_PROBE = (
    "import base64, pickle, sys\n"
    "from stubpy.analysis.loading._module_loader import ModuleLoader\n"
    "root, policy = pickle.loads(base64.b64decode(sys.argv[2]))\n"
    "with ModuleLoader(root, policy=policy, import_timeout=0) as loader:\n"
    "    loader.load(sys.argv[1])\n"
)


def import_finishes(path: Path, root: Path | None, policy: Any, timeout: float) -> bool:
    """Return whether importing *path* in a child process finishes within *timeout* seconds.

    The child's exit code is ignored: only a hang counts.  ``timeout`` of ``0``
    waits forever.  Pyodide has no subprocesses, so there the answer is always ``True``.

    Parameters
    ----------
    path : Path
        The file to import.
    root : Path, optional
        The loader's explicit root.
    policy : ImportPolicy, optional
        The loader's import policy.
    timeout : float
        Seconds to wait; ``0`` means no limit.

    Returns
    -------
    bool
        ``False`` when the child had to be killed.

    Examples
    --------
    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as d:
    ...     _ = Path(d, "mod.py").write_text("X = 1\\n")
    ...     import_finishes(Path(d, "mod.py"), None, None, 60)
    True
    """
    if sys.platform == "emscripten":
        return True
    payload = base64.b64encode(pickle.dumps((root, policy))).decode("ascii")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([p for p in sys.path if p] + [env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-c", _PROBE, str(path), payload],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
    )
    try:
        proc.wait(timeout=timeout if timeout > 0 else None)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return False
    return True
