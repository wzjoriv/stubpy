"""Colour ramps."""
from __future__ import annotations

__all__ = ["ramp", "remap"]


def ramp(steps: int) -> list[str]:
    """A grey ramp."""
    return ["#808080"] * steps


def remap(fn, value):
    """Annotations set at run time from another module's TypeVar: the stub imports ``T`` from where it is declared."""
    return fn(value)


def _annotate_remap() -> None:
    import typing

    from .._internal import _typing as _ty
    remap.__annotations__ = {"fn": typing.Callable[[_ty.T], float], "value": _ty.T, "return": float}


_annotate_remap()
