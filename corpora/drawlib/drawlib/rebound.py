"""An imported name the module rebinds at run time (numpy's numerictypes: ``from builtins import bool``, then
its scalar types fill ``globals()``, so its ``bool`` is ``numpy.bool`` and ``bool_`` another name for it)."""
from builtins import bool  # noqa: A004

__all__ = ["bool", "bool_", "is_on"]


def is_on(value: object) -> bool:
    return value is not None


def _scalar_types() -> dict[str, type]:
    class Bool:
        def flipped(self) -> int:
            return 0

        def __eq__(self, other):
            return self is other

        __hash__ = object.__hash__

    Bool.__name__ = Bool.__qualname__ = "bool"
    return {"bool": Bool, "bool_": Bool}


globals().update(_scalar_types())
