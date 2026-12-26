"""
Name rules shared across stubpy's sub-packages: privacy and module privacy.
"""
from __future__ import annotations

import keyword
from typing import Any

from stubpy._constants import DISPLAY_PROTOCOL, INTERPRETER_DUNDERS


def is_private_name(name: str) -> bool:
    """Return ``True`` for a ``_name`` that is neither a dunder nor a display protocol name (``_repr_html_``).

    Examples
    --------
    >>> is_private_name("_x"), is_private_name("__init__"), is_private_name("_repr_svg_"), is_private_name("x")
    (True, False, False, False)
    """
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__")) and name not in DISPLAY_PROTOCOL


def is_dunder(name: str) -> bool:
    """Return ``True`` for a ``__name__``."""
    return len(name) > 4 and name.startswith("__") and name.endswith("__")


def declared_dunder(name: str) -> bool:
    """Return ``True`` for a dunder a class declares as a member: any but the ones the interpreter manages.

    Examples
    --------
    >>> declared_dunder("__array__"), declared_dunder("__eq__"), declared_dunder("__weakref__")
    (True, True, False)
    """
    return is_dunder(name) and name not in INTERPRETER_DUNDERS


def is_private_module(name: str) -> bool:
    """Return ``True`` when a part of the dotted module *name* starts with a single ``_``.

    Examples
    --------
    >>> is_private_module("pkg._types"), is_private_module("pkg.types"), is_private_module("__main__")
    (True, False, False)
    """
    return any(part.startswith("_") and not part.startswith("__") for part in name.split("."))


def hidden(name: str, config: Any) -> bool:
    """Return ``True`` when *name* starts with ``_``, is not a display protocol name and *config* does not include
    private names."""
    return name.startswith("_") and name not in DISPLAY_PROTOCOL and not getattr(config, "include_private", False)


def member_key(owner: str, name: str) -> str:
    """The requested name that keeps the private member *name* of the class *owner*, dotted in its module.

    Examples
    --------
    >>> member_key("Outer.Registry", "_add")
    'Outer.Registry:_add'
    """
    return f"{owner}:{name}"


def declarable(name: str) -> bool:
    """True when *name* can be declared in a stub: an identifier that is not a keyword.

    Attributes set with ``setattr`` or listed in ``__slots__`` can be named ``return`` or
    ``my-field``; a stub cannot spell those.

    Examples
    --------
    >>> declarable("value"), declarable("return"), declarable("my-field")
    (True, False, False)
    """
    return name.isidentifier() and not keyword.iskeyword(name)
