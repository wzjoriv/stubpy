"""Names other modules import from here instead of from the standard library."""
from __future__ import annotations

from collections.abc import Mapping, MutableMapping

str = str  # a Python 2/3 compatibility alias (requests.compat)
bytes = bytes


from fnmatch import fnmatch  # noqa: E402

std_fnmatch = fnmatch


def fnmatch(name: str, pattern: str) -> bool:  # noqa: F811  # redefines the import (numpy.testing's assert_almost_equal)
    return std_fnmatch(name.lower(), pattern.lower())
