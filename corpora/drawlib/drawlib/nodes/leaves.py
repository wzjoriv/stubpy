"""Subclasses, in another module, that override their bases' ``Final`` attributes."""
from typing import Final

from . import Element, Labeled


class Paragraph(Element):
    """Overrides ``valid_attributes`` and ``child_separator``."""

    valid_attributes: Final = Element.valid_attributes + ("align",)
    child_separator: Final = " "


class Message(Labeled, Element):
    """Inherits ``list_attributes`` from both bases."""
