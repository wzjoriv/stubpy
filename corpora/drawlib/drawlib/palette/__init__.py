"""Re-exports assembled the ways large packages build ``__all__`` (numpy's ``_core``)."""
from __future__ import annotations

from . import blend, ramps, swatches
from ._spectrum import Spectrum
from .blend import *
from .ramps import *
from .swatches import *

__all__ = ["DEFAULT", "Spectrum"]
__all__ += swatches.__all__
__all__.extend(blend.__all__)

DEFAULT = "white"


def _extend_all(module: object) -> None:
    """Append a module's exports to ``__all__``, as numpy's ``extend_all`` does."""
    for name in module.__all__:  # type: ignore[attr-defined]
        if name not in __all__:
            __all__.append(name)


_extend_all(ramps)
