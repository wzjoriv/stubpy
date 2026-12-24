"""One of two backends star-imported under a runtime flag (numba.cuda's simulator and device modules)."""
from ._config import SIMULATE

if SIMULATE:
    from ._simulated import *
else:
    from ._native import *
