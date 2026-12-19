"""
``inspect.Parameter`` objects built from harvested source parameters.
"""
from __future__ import annotations

import ast
import inspect
from typing import Any

from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo, NonLiteralDefault, RawParam

from .index import SourceModule

_KINDS = {
    "POSITIONAL_ONLY": inspect.Parameter.POSITIONAL_ONLY,
    "POSITIONAL_OR_KEYWORD": inspect.Parameter.POSITIONAL_OR_KEYWORD,
    "VAR_POSITIONAL": inspect.Parameter.VAR_POSITIONAL,
    "KEYWORD_ONLY": inspect.Parameter.KEYWORD_ONLY,
    "VAR_KEYWORD": inspect.Parameter.VAR_KEYWORD,
}


class InferredType(str):
    """A parameter type inferred from its literal default, not written: a documented type outranks it."""


class SourceHints(dict):
    """Empty hints marking parameters whose annotation and default are source text written in *module*.

    *docs* holds ``(name, docstring)`` pairs that may document the parameters, nearest first.
    """

    def __init__(self, module: SourceModule | None = None, docs: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__()
        self.module = module
        self.docs = docs


def source_docs(name: str, info: FunctionInfo, owner: ClassInfo | None = None) -> tuple[tuple[str, str], ...]:
    """The docstrings of *info* (named *name*) and, for ``__init__``, of its class *owner*."""
    docs = [(name, info.docstring)]
    if owner is not None and info.name == "__init__":
        docs.append((owner.name, owner.docstring))
    return tuple((n, d) for n, d in docs if d)


def literal_default(text: str) -> Any:
    """Evaluate a literal default, or wrap a non-literal one in :class:`NonLiteralDefault`."""
    try:
        return ast.literal_eval(text)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return NonLiteralDefault(text)


def parameter(rp: RawParam) -> inspect.Parameter:
    """Return the :class:`inspect.Parameter` of one harvested parameter."""
    default: Any = inspect.Parameter.empty if rp.default_repr is None else literal_default(rp.default_repr)
    annotation: Any = rp.annotation_str or (InferredType(rp.inferred_type_str) if rp.inferred_type_str
                                            else inspect.Parameter.empty)
    kind = _KINDS.get(rp.kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    return inspect.Parameter(rp.name, kind, default=default, annotation=annotation)


def is_static(info: FunctionInfo) -> bool:
    """True for a ``@staticmethod``."""
    return any(d.rpartition(".")[2] == "staticmethod" for d in info.decorators)


def own_params(info: FunctionInfo, method: bool) -> list[inspect.Parameter]:
    """Return *info*'s parameters; a method's receiver (first positional parameter) is dropped."""
    raw = list(info.raw_params)
    receiver = method and (not is_static(info) or info.name == "__new__")
    if receiver and raw and raw[0].kind in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD"):
        raw = raw[1:]
    elif method and not receiver:
        raw = [p for p in raw if p.name not in ("self", "cls")]
    return [parameter(rp) for rp in raw]
