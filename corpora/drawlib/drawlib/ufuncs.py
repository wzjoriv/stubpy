"""Star-imports functions whose ``__module__`` names a facade that does not define them (numpy's umath)."""
from ._internal._ufuncs import *  # noqa: F403

__all__ = ["hypot"]
