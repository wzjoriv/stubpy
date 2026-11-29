"""
Name rules shared across stubpy's sub-packages: privacy and module privacy.
"""
from __future__ import annotations

from typing import Any


def is_private_name(name: str) -> bool:
    """Return ``True`` for a ``_name`` that is not a dunder.

    Examples
    --------
    >>> is_private_name("_x"), is_private_name("__init__"), is_private_name("x")
    (True, False, False)
    """
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def is_private_module(name: str) -> bool:
    """Return ``True`` when a part of the dotted module *name* starts with a single ``_``.

    Examples
    --------
    >>> is_private_module("pkg._types"), is_private_module("pkg.types"), is_private_module("__main__")
    (True, False, False)
    """
    return any(part.startswith("_") and not part.startswith("__") for part in name.split("."))


def hidden(name: str, config: Any) -> bool:
    """Return ``True`` when *name* starts with ``_`` and *config* does not include private names."""
    return name.startswith("_") and not getattr(config, "include_private", False)
