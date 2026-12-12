"""
Renamed options: the release that removes the old spellings and the warnings they raise.
"""
from __future__ import annotations

import warnings
from typing import Any

REMOVED_IN = "1.23.0"


class StubpyDeprecationWarning(DeprecationWarning):
    """A deprecated stubpy option, flag or value."""


def message(old: str, new: str, note: str = "") -> str:
    """The warning text for *old*, replaced by *new*."""
    return f"{old} is deprecated and will be removed in stubpy {REMOVED_IN}; use {new}{note}"


def warn(old: str, new: str, note: str = "", stacklevel: int = 3) -> None:
    """Emit the :class:`StubpyDeprecationWarning` for *old*."""
    warnings.warn(message(old, new, note), StubpyDeprecationWarning, stacklevel=stacklevel)


def both(old: str, new: str) -> str:
    """The error text for a call that gives *old* and *new* together."""
    return f"{old} and {new} cannot both be given; {old} is deprecated, use only {new}"


def renamed_kwarg(old: str, old_value: Any, new: str, new_value: Any, stacklevel: int = 4) -> Any:
    """The value of the keyword *new*, taken from *old* (with a warning) when only *old* was given."""
    if old_value is None:
        return new_value
    if new_value is not None:
        raise TypeError(both(repr(old), repr(new)))
    warn(repr(old), repr(new), stacklevel=stacklevel)
    return old_value
