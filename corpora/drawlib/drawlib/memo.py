"""An optional import whose fallback imports the same name from a package that is not installed (kombu's
utils.objects)."""
from __future__ import annotations

try:
    from functools import cached_property as _cached_property
except ImportError:
    from drawlib_backport_never_installed import cached_property as _cached_property


class memo(_cached_property):
    """A cached property that can also be reset."""
