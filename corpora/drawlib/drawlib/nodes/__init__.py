"""Node classes that mark class attributes ``Final`` and still override them, as docutils does."""
from typing import ClassVar, Final


class Node:
    """A node."""

    tagname: str
    content_model: ClassVar[tuple[str, ...]] = ()


class Text(Node, str):
    """A text node: its ``Final`` overrides the writable ``Node.tagname``."""

    tagname: Final = "#text"


class Element(Node):
    """An element whose ``Final`` attributes subclasses override."""

    tagname: Final = "element"
    list_attributes: Final = ("ids", "classes")
    valid_attributes: Final = list_attributes + ("source",)
    content_model: Final = ("body",)
    child_separator: Final = "\n\n"
    unique: Final = "kept"


class Labeled:
    """A mixin binding ``list_attributes`` beside ``Element``'s."""

    list_attributes: Final = ("ids", "backrefs")
