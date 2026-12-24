"""Annotations that reach other submodules of a package through one plain import (numba's ``ir_utils``:
``import numba.core.inline_closurecall`` and ``flags: "numba.core.compiler.Flags"``)."""
import drawlib.attributes.length


def unit_of(length: drawlib.attributes.length.Length) -> drawlib.attributes.length.Unit:
    return length.unit


def masked(mask: "drawlib.palette.blend.Mask", value: "drawlib.attributes.values.IRI") -> None:
    return None
