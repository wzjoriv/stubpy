"""Private aliases other tool modules annotate with."""
from __future__ import annotations

from functools import partial
from types import FunctionType, LambdaType, MethodType
from typing import TYPE_CHECKING, TypeAlias, Union

if TYPE_CHECKING:
    from drawlib.elements.base import Element

Callback: TypeAlias = LambdaType | FunctionType | MethodType | partial
Target = Union["Element", list]
