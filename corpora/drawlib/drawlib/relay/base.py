"""Imports names from a sibling without listing ``__all__``."""
import copy
from functools import reduce

from .points import Switch, flip


def toggle(on: bool) -> bool:
    """Toggle *on*."""
    return on


class Lamp:
    """A lamp."""

    switch: Switch
