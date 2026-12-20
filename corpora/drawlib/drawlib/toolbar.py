"""Classes named like the tool classes they extend, which the stub reaches through their package."""
from __future__ import annotations

from . import tools


class Tool(tools.Tool):
    """A toolbar tool, named like the tool it extends."""


class Picker(tools.pickers.Picker):
    """A toolbar picker, named like the picker it extends."""
