"""
The one gate for type text written into stubs: a text and the imports it needs, applied only when accepted.
"""
from __future__ import annotations

from ._binder import MISSING, TYPEVARS, Binder, Binding, aliases_typing_form, public_home
from ._reexported import through_reexports
from ._source_names import bind_own_imports, root_names
from ._static_names import bind_written_in, name_bindings, name_imports, respelled, written_in
from ._text import TypeText, accept, staged

__all__ = [
    "MISSING", "TYPEVARS", "Binder", "Binding", "TypeText", "accept", "aliases_typing_form", "bind_own_imports",
    "bind_written_in", "name_bindings", "name_imports", "public_home", "respelled", "root_names", "staged",
    "through_reexports",
    "written_in",
]
