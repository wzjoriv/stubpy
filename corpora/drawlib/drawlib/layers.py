"""Forwarding to a function whose parameter names a class its defining module's package re-exports."""
from .groups import core

__all__ = ["layer"]


def layer(**options: object) -> None:
    """Forwards to ``core.gather``."""
    core.gather(**options)  # type: ignore[arg-type]
