"""
Signatures of compiled callables from text signatures, binding docstrings and nanobind metadata.
"""
from __future__ import annotations

from ._arrays import array_metadata
from ._constants import ANY_ARRAY
from ._doc_returns import doc_return_type
from ._text import BUFFER_TYPE, C_TYPES, matching_paren, normalize_type, split_top
from .models import Param, Signature
from .parse import docstring_signatures, parse_signature, strip_signature_lines
from .sources import class_signatures, from_inspect, nanobind_signatures, signatures_of

__all__ = [
    "ANY_ARRAY",
    "array_metadata",
    "BUFFER_TYPE",
    "C_TYPES",
    "Param",
    "class_signatures",
    "Signature",
    "doc_return_type",
    "docstring_signatures",
    "from_inspect",
    "nanobind_signatures",
    "matching_paren",
    "normalize_type",
    "parse_signature",
    "signatures_of",
    "split_top",
    "strip_signature_lines",
]
