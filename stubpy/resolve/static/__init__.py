"""
Static ``**kwargs`` / ``*args`` back-tracing: classes, functions and imports read from source only.
"""
from ._attrs import AttrsField, attrs_fields
from ._lookup import ClassRef, FuncRef, PartialRef, generic_params, method_ref
from ._mro import static_mro
from ._raw import InferredType, SourceHints, literal_default, own_params
from ._special import kind_of
from .index import SourceIndex, SourceModule, dotted_name
from .params import StaticResolver
from .unpack import unpacked_typeddict

__all__ = [
    "AttrsField",
    "ClassRef",
    "FuncRef",
    "InferredType",
    "PartialRef",
    "SourceHints",
    "SourceIndex",
    "SourceModule",
    "StaticResolver",
    "attrs_fields",
    "dotted_name",
    "generic_params",
    "kind_of",
    "literal_default",
    "method_ref",
    "own_params",
    "static_mro",
    "unpacked_typeddict",
]
