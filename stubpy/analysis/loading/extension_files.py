"""
Recognise extension-module files, their module names and whether this interpreter can import them.
"""
from __future__ import annotations

import importlib.machinery
import re
from pathlib import Path

from .._constants import EXTENSION_FILE_SUFFIXES

__all__ = ["is_extension_file", "module_stem", "is_current_abi"]

_ABI_TAG = re.compile(r"\.[\w-]+$")


def is_extension_file(path: str | Path) -> bool:
    """Report whether a path is an extension-module file.

    Matches ``.pyd`` and ``.so`` suffixes whatever interpreter the file was
    built for.

    Parameters
    ----------
    path : str or pathlib.Path
        The file to test.

    Returns
    -------
    bool
        ``True`` for a ``.pyd`` or ``.so`` file.

    Examples
    --------
    >>> is_extension_file("_x.cp311-win_amd64.pyd"), is_extension_file("x.py")
    (True, False)
    """
    return Path(path).suffix in EXTENSION_FILE_SUFFIXES


def module_stem(path: str | Path) -> str:
    """Return the module name a file defines.

    For an extension file the ABI tag is dropped, so
    ``_x.cp311-win_amd64.pyd`` gives ``_x``.

    Parameters
    ----------
    path : str or pathlib.Path
        A source or extension-module file.

    Returns
    -------
    str
        The module name without suffix or ABI tag.

    Examples
    --------
    >>> module_stem("pkg/_x.cp311-win_amd64.pyd")
    '_x'
    >>> module_stem("pkg/mod.py")
    'mod'
    """
    p = Path(path)
    if not is_extension_file(p):
        return p.stem
    return _ABI_TAG.sub("", p.stem) if "." in p.stem else p.stem


def is_current_abi(path: str | Path) -> bool:
    """Report whether this interpreter can import an extension file.

    The file's whole suffix, ABI tag included, must be one this interpreter
    loads.

    Parameters
    ----------
    path : str or pathlib.Path
        The extension file.

    Returns
    -------
    bool
        ``True`` when the file's suffix is in
        :data:`importlib.machinery.EXTENSION_SUFFIXES`.

    Examples
    --------
    >>> is_current_abi("_x.cp1-nothing.pyd")
    False
    """
    name = Path(path).name
    return name[len(module_stem(path)):] in importlib.machinery.EXTENSION_SUFFIXES
