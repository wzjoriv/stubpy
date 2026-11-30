"""
Type variables of a bound method's class, replaced by what the instance's class binds them to
(``get = _FORMATS.get`` on a ``FormatRegistry(Registry[Format])`` returns ``Format``, not ``T``).
"""
from __future__ import annotations

import io
import tokenize
import types
import typing
from typing import Any

from stubpy.state.context import StubContext

from .._source.shadowed_builtins import is_type_reference
from ..annotations import annotation_to_str


def typevar_bindings(cls: type) -> dict[Any, Any]:
    """``{TypeVar: bound type}`` from the generic bases along *cls*'s MRO, chains resolved.

    Examples
    --------
    >>> T = typing.TypeVar("T")
    >>> class Box(typing.Generic[T]): ...
    >>> class IntBox(Box[int]): ...
    >>> typevar_bindings(IntBox)[T]
    <class 'int'>
    """
    found: dict[Any, Any] = {}
    for klass in reversed(cls.__mro__):
        for base in getattr(klass, "__orig_bases__", ()):
            origin = typing.get_origin(base)
            params = getattr(origin, "__parameters__", ())
            for param, arg in zip(params, typing.get_args(base), strict=False):
                found[param] = found.get(arg, arg) if isinstance(arg, typing.TypeVar) else arg
    return {k: v for k, v in found.items() if not isinstance(v, typing.TypeVar)}


def substitute_bound_typevars(text: str, method: Any, ctx: StubContext) -> str:
    """*text* (a function stub) with the method's class type variables replaced by the instance's bindings."""
    if not isinstance(method, types.MethodType):
        return text
    owner = method.__self__
    bindings = typevar_bindings(type(owner)) if not isinstance(owner, type) else {}
    names = {tv.__name__: annotation_to_str(arg, ctx) for tv, arg in bindings.items()}
    names = {k: v for k, v in names.items() if v}
    if not names:
        return text
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text
    lines = text.splitlines(keepends=True)
    edits = [(tok.start, len(tok.string), names[tok.string]) for i, tok in enumerate(tokens)
             if tok.type == tokenize.NAME and tok.string in names and is_type_reference(tokens, i)]
    for (row, col), width, new in sorted(edits, reverse=True):
        line = lines[row - 1]
        lines[row - 1] = f"{line[:col]}{new}{line[col + width:]}"
    return "".join(lines)
