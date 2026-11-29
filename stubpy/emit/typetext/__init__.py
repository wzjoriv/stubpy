"""
The one gate for type text written into stubs: a text and the imports it needs, applied only when accepted.
"""
from __future__ import annotations

from ._source_names import bind_own_imports, root_names
from ._static_names import bind_written_in, name_imports, written_in
from ._text import TypeText, accept, staged

__all__ = ["TypeText", "accept", "bind_own_imports", "bind_written_in", "name_imports", "root_names", "staged", "written_in"]
