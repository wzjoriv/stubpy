"""A standard library base's class setting overridden without an annotation: ``Template.delimiter`` is a
``ClassVar`` in its stubs, and ``Template.__init_subclass__`` sets ``pattern`` on every subclass."""
from __future__ import annotations

from string import Template


class Percent(Template):
    delimiter = "%"
