"""Brushes whose overrides leave out the types their base methods declare."""
from __future__ import annotations

from ._base import Brush, DocBrush, Stamp
from .strokes import Airbrush, DocPen, Pen, Quill, SealStamp

__all__ = ["Airbrush", "Brush", "DocBrush", "DocPen", "Pen", "Quill", "SealStamp", "Stamp"]
