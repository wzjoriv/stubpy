"""Compatibility names bound to builtins, as pyarrow binds ``ArrowIOError = IOError``."""
from __future__ import annotations

from ._errors import TimeoutError  # noqa: A004

DrawIOError = IOError
error = OSError
read_text = open
DrawTimeout = TimeoutError  # this module's own TimeoutError, imported over the builtin
