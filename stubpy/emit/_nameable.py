"""
The class a stub can name for a runtime value whose own class was built inside a function.
"""
from __future__ import annotations

import sys


def nameable_class(kind: type) -> type | None:
    """Return *kind*, or for a ``<locals>`` class its nearest base reachable at its public home.

    ``None`` when only ``object`` remains, or *kind* has some other unnameable qualname.
    """
    if "<locals>" not in kind.__qualname__:
        return None if "<" in kind.__qualname__ else kind
    for cls in kind.__mro__[1:]:
        if cls is object:
            return None
        if "<" not in cls.__qualname__ and _at_home(cls):
            return cls
    return None


def _at_home(cls: type) -> bool:
    found: object = sys.modules.get(cls.__module__)
    for part in cls.__qualname__.split("."):
        found = getattr(found, part, None)
    return found is cls
