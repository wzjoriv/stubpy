"""Option groups built on a base class the module imports and then deletes."""
from ._base import __switches


class Compat(__switches):
    """Compatibility switches."""

    strict: bool = False


del __switches
