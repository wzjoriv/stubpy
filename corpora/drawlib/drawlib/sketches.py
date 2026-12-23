"""Docstring layouts whose types live where a line-by-line reading misses or misreads them."""
from __future__ import annotations


def outline(opts=None, size=None):
    """Outline a sketch.

    Args:
        opts: Drawing options, with the keys:
            size (int): Stroke size in pixels.
        size: Canvas size, as a name.
    """
    return opts, size


def trace(points, scale):
    """Trace points.

    :param points: The points.
    :type points: list[
        tuple[float, float]]
    :param float scale: The scale.
    """
    return points, scale


def hatch(spacing):
    """Hatch an area.

    :param list of float spacing: Gaps between lines.
    """
    return spacing
