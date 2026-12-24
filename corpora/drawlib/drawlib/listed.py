"""``__all__`` declared with an annotation (docutils' ``__all__: Final = (...)``) still limits the stub's names."""
from typing import Final

__all__: Final = ("blend", "Swatch")


class Swatch:
    name: str


def blend(a: Swatch, b: Swatch) -> Swatch:
    return a


def helper_not_listed() -> int:
    return 0
