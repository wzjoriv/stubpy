"""Names other modules import from here instead of from the standard library."""
from __future__ import annotations

from collections.abc import Mapping, MutableMapping

str = str  # a Python 2/3 compatibility alias (requests.compat)
bytes = bytes
