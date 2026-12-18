"""Names unpacked from calls: typed by element, by a variadic tuple, through a starred target, or not at all."""
from ._internal._browse import Item, mismatched, pair, sizes, views

__all__ = ["first", "get", "left", "list_", "odd", "rest", "right", "small", "swatches"]

TABLE = {"a": Item()}
list_, get, swatches = views(TABLE)
small, *rest = sizes()
first, second = views(TABLE)[:2]
left, right = pair()
odd, even = mismatched()
