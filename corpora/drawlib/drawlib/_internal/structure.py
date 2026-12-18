"""Aliases naming the parts of a path, shared by the modules of this private package."""

from collections.abc import Sequence
from typing import Any, TypeAlias, Union

Stage = tuple[Any, ...]
Chain = Sequence[Stage]
Joint: TypeAlias = tuple[float, float]
Span = Union[int, slice]
