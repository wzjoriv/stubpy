"""
The one gate for type text written into stubs: a text and the imports it needs, applied only when accepted.
"""
from __future__ import annotations

from ._source_names import bind_own_imports, root_names
from ._text import TypeText, accept, staged

__all__ = ["TypeText", "accept", "bind_own_imports", "root_names", "staged"]
