"""
The one gate for type text written into stubs: a text and the imports it needs, applied only when accepted.
"""
from __future__ import annotations

from ._binder import MISSING, TYPEVARS, Binder, Binding, aliases_typing_form, harvested_source, public_home
from ._chains import exports, reachable_chains
from ._cython import cython_module
from ._reexported import through_reexports
from ._render import MemberKind, MemberType, SourceText, evaluated, render_type, written_type
from ._scope import class_scope, hidden_member, module_scope, nested_bare, nested_qualified
from ._source_names import bind_own_imports, binds_in_stub, own_text, root_names
from ._static_names import bind_written_in, name_bindings, name_imports, respelled, written_in
from ._style import restyle, style_text
from ._text import TypeText, accept, staged
from ._written import (
    bind_written_name,
    bind_written_names,
    is_overload_line,
    overload_decorator,
    rebind,
    written_decorator,
)

__all__ = [
    "MISSING", "TYPEVARS", "Binder", "Binding", "MemberKind", "MemberType", "SourceText", "TypeText", "accept", "aliases_typing_form", "bind_own_imports",
    "binds_in_stub", "class_scope", "hidden_member", "cython_module", "exports", "module_scope", "nested_bare", "nested_qualified",
    "bind_written_in", "bind_written_name", "bind_written_names", "is_overload_line", "overload_decorator", "rebind", "evaluated", "harvested_source", "name_bindings", "name_imports", "own_text", "public_home", "reachable_chains", "render_type", "respelled", "restyle", "root_names", "staged", "style_text", "written_decorator",
    "through_reexports",
    "written_in", "written_type",
]
