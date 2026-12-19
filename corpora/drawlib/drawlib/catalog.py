"""Names unpacked from calls: typed by element, by a variadic tuple, through a starred target, after a literal index or
slice, or not at all."""
from ._internal._browse import Item, mismatched, pair, sizes, views

__all__ = [
    "every", "first", "get", "last", "left", "leftover", "list_", "odd", "picked", "rest", "right", "shifted", "small", "spare",
    "swatches", "third", "trimmed",
]

TABLE = {"a": Item()}
list_, get, swatches = views(TABLE)
small, *rest = sizes()
first, second = views(TABLE)[:2]
third = views(TABLE)[2]
last = views(TABLE)[-1]
every, = views(TABLE)[1:3:2]
trimmed = views(TABLE)[::2]
shifted, spare = sizes()[1:3]
STEP = 1
picked = views(TABLE)[STEP]
left, right = pair()
odd, even = mismatched()
leftover, = mismatched()[1:]
