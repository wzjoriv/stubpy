"""PEP 695 spellings of shared aliases. Imported only on Python 3.12+."""

from collections.abc import Callable, Hashable, Iterable, Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._typing import ElementId

__all__ = ["Index", "Keyed", "Matrix6", "Pair", "Slot", "Stack", "Table", "first", "keep", "last", "zipped"]

type Pair[T] = tuple[T, T]
type Matrix6 = tuple[float, float, float, float, float, float]


class Stack[T]:
    """LIFO stack used to track the current insertion parent."""

    __slots__ = ("_items",)

    def __init__(self, items: Iterable[T] = ()) -> None:
        self._items: list[T] = list(items)

    def push(self, item: T) -> T:
        self._items.append(item)
        return item

    def pop(self) -> T:
        return self._items.pop()

    def peek(self) -> T:
        return self._items[-1]

    def __len__(self) -> int:
        return len(self._items)

    def __bool__(self) -> bool:
        return bool(self._items)

    def __iter__(self) -> Iterator[T]:
        return reversed(self._items)


def first[T](items: Iterable[T], default: T) -> T:
    """Return the first item of *items*, or *default* when empty."""
    for item in items:
        return item
    return default


type Table[K] = dict[K, list[K]]


class Slot[V]:
    """A generic class whose parameter name no other declaration in this module uses."""

    def __init__(self, value: V) -> None:
        self.value = value

    def get(self) -> V:
        return self.value


def zipped[A, B](keys: list[A], values: list[B]) -> dict[A, B]:
    """A generic function whose parameter names no other declaration in this module uses."""
    return dict(zip(keys, values))


# Its value names a type-checking-only import, so reading the live value raises NameError.
type Index = dict[str, ElementId]


class Keyed[K: Hashable]:
    """A class whose parameter bound names an import nothing else in the module uses."""


def keep[F: Callable[..., object]](func: F) -> F:
    """A decorator whose parameter bound is the only use of ``Callable``."""
    return func


import sys  # noqa: E402

if sys.version_info >= (3, 13):

    def last[T](items: list[T]) -> T:
        """PEP 695 inside a version branch: lowered to ``T = TypeVar("T")``, whose import must be recorded."""
        return items[-1]
