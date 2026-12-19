"""A subpackage whose name is re-bound to the function of its same-named submodule."""
from __future__ import annotations

from . import swirl
from .swirl import Twist, swirl

__all__ = ["Twist", "swirl"]
