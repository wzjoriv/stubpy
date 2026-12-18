"""Forwarding to a function whose parameter names a class only a sibling public module re-exports."""
from ._internal import _mark

__all__ = ["stamp"]


def stamp(**options: object) -> None:
    """Forwards to ``_mark.place``."""
    _mark.place(**options)  # type: ignore[arg-type]
