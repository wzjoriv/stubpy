"""Star re-exports of modules without ``__all__``, and a name the package also defines."""
from .base import *
from .points import *

__all__ = ["Lamp", "Switch", "copy", "flip", "reduce", "solid", "toggle"]


def toggle(on: bool) -> bool:
    """Redefines a name ``.base`` binds, so the stars are written out name by name."""
    return not on
