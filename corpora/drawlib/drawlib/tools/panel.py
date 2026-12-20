"""Annotations reaching names through modules, private aliases and names this module shadows."""
from __future__ import annotations

import drawlib
from drawlib.tools import base
from drawlib.tools import format as fmt

from ._convert import parse
from ._kinds import Callback, Target


class Element:
    """A panel element, named like the drawing element it wraps."""


class Literal:
    """A literal panel value, named like the ``typing`` form."""


class Converter:
    convert = staticmethod(parse)


def name_of(func: Callback) -> str:
    return func.__name__


def describe(func: fmt.Callback | None = None) -> str:
    return fmt.describe(func)


def wrap(target: Target, size: int = base.SIZES[0]) -> Element:
    return Element()


def attach(tool: drawlib.tools.handlers.Tool) -> None:
    pass
