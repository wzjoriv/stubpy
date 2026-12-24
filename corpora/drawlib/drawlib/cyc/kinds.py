"""Reads the class from a registry and makes a subclass at run time (numpy's numerictypes:
``generic = allTypes["generic"]``, then ``globals()`` gets the scalar types)."""
from ._impl import registry

__all__ = ["Base", "Leaf"]

Base = registry["Base"]


def _types() -> dict[str, type]:
    return {"Leaf": type("Leaf", (Base,), {"__module__": "drawlib.cyc.kinds"})}


globals().update(_types())
