"""Aliases a private enum of a submodule an extension builds with no file (cryptography's ``_Reasons``)."""
from __future__ import annotations

from rasterlib._filters import errors as filter_errors

_Reason = filter_errors._Reason


class FilterRefused(Exception):
    def __init__(self, message: str, reason: _Reason | None = None) -> None:
        super().__init__(message)
