"""A variable declared once, then reassigned per platform (rich's ``_win32_console.windll``)."""
from __future__ import annotations

import ctypes
import sys
from typing import Any

loader: Any = None
if sys.platform == "win32":
    loader = ctypes.LibraryLoader(ctypes.CDLL)
else:
    loader = ctypes.LibraryLoader(ctypes.CDLL)


def load(name: str) -> Any:
    """Load the library *name* through ``loader``."""
    return getattr(loader, name)
