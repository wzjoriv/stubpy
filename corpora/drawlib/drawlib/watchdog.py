"""A module defining its own class named like one a forwarded parameter is annotated with."""
from __future__ import annotations

from ._errors import pause, retry

__all__ = ["TimeoutError", "guard", "hold"]


class TimeoutError(Exception):  # noqa: A001
    """This module's own timeout, not ``drawlib._errors.TimeoutError``."""


def guard(**options: object) -> None:
    """Forwards to ``retry``, whose ``failure`` is annotated with the other ``TimeoutError``."""
    retry(**options)  # type: ignore[arg-type]


def hold(**options: object) -> None:
    """Forwards to ``pause``, whose ``budget`` is annotated with a class private to ``drawlib._errors``."""
    pause(**options)  # type: ignore[arg-type]
