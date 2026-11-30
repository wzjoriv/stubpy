"""Fills its namespace at run time from the selected implementation (zmq.backend): nothing is defined here."""
from ._internal import _kernels as _impl

_chosen = {name: getattr(_impl, name) for name in ("blend", "scale")}
_chosen["LIMIT"] = 64
globals().update(_chosen)

__all__ = list(_chosen)
