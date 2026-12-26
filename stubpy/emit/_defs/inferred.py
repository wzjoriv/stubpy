"""
Types inferred where the source has none: safe return types, docstring types of forwarded parameters
and parameter types from defaults.
"""
from __future__ import annotations

import functools
import inspect
from typing import Any

from stubpy._constants import SELF_RETURN
from stubpy.analysis.docstrings import DocstringTypes, parse_docstring_types
from stubpy.analysis.harvest.models import FunctionInfo
from stubpy.analysis.symbols.models import ClassSymbol
from stubpy.compiled.detect import has_text_signature
from stubpy.config import DefaultInference
from stubpy.resolve import ParamWithHints, unwrap_callable
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

from ..annotations.params import documented_type, is_plain_annotation, literal_strings
from ..signature import infer_default_type
from .doc_sources import doc_sources

_SELF_SINCE = (3, 11)


def inferred_return_text(info: FunctionInfo | None, ctx: StubContext, class_name: str | None = None) -> str:
    """Return the safe return type harvested for *info*, or ``""`` when there is none or it does not apply here."""
    found = getattr(info, "raw_inferred_return", None)
    if not found:
        return ""
    if found == SELF_RETURN:
        if class_name is None:
            return ""
        return SELF_RETURN if ctx.config.target_version >= _SELF_SINCE else class_name
    named = getattr(info, "inferred_return_class", None)
    if named is not None:
        table = ctx.symbol_table
        known = table is not None and isinstance(table.get(named), ClassSymbol)
        return named if known or named == class_name else ""
    return found


def default_type(p: inspect.Parameter, covered: dict[str, str], fn: Any, info: FunctionInfo | None,
                 ctx: StubContext) -> str | None:
    """The type of *p*'s default, unless its signature is compiled-callable text under ``default_inference="source"``."""
    if ctx.config.default_inference is DefaultInference.SOURCE and (
            (info is not None and info.text_signature) or (fn is not None and has_text_signature(unwrap_callable(fn)))):
        return None
    return infer_default_type(p, covered)


def documented_types(fn: Any, info: FunctionInfo | None, ctx: StubContext, report: bool = True) -> DocstringTypes:
    """The docstring types of *fn* (or, without a live object, of its source *info*) under ``infer_types``.

    The return type is kept only when it is a stub annotation whose names bind (see :func:`documented_type`).
    """
    if not ctx.config.infer_types:
        return DocstringTypes()
    doc = getattr(fn, "__doc__", None) if fn is not None else None
    if not isinstance(doc, str) or not doc.strip():
        doc = info.docstring if info is not None else None
    parsed = parse_docstring_types(doc)
    loose = [f"{k}: {v}" for k, v in parsed.params.items() if documented_type(literal_strings(v), ctx) is None]
    if parsed.returns:
        returns = documented_type(parsed.returns, ctx)
        if returns is None:
            loose.append(f"return: {parsed.returns}")
        parsed = DocstringTypes(parsed.params, returns.text if returns is not None else None)
    filled = len(parsed.params) - sum(not t.startswith("return: ") for t in loose) + (parsed.returns is not None)
    if report and (filled or loose):
        name = info.name if info is not None else getattr(fn, "__qualname__", "?")
        note = f"Docstring types: {filled} filled"
        if loose:
            note += f"; kept as comments (names that do not bind): {', '.join(loose)}"
        ctx.diagnostics.info(Stage.EMIT, name, note)
    return parsed


@functools.lru_cache(maxsize=256)
def _documented(doc: str) -> dict[str, str]:
    return {k: v for k, v in parse_docstring_types(doc).params.items() if is_plain_annotation(v)}


def with_callee_types(
    params: list[ParamWithHints], own: Any, info: FunctionInfo | None, types: dict[str, str],
    cls: type | None = None, method_name: str | None = None,
) -> dict[str, str]:
    """Return *types* plus the docstring types of parameters forwarded from another callable.

    A forwarded parameter takes its type from the nearest docstring that documents it, the same one its forwarded
    description comes from (:func:`~stubpy.emit._defs.doc_sources.doc_sources`: along the MRO, from source or at
    run time). Only types made of builtins and ``typing`` names are taken; parameters of *own* itself are left to
    ``infer_types``.
    """
    own_fn = unwrap_callable(own) if own is not None else None
    own_names = {rp.name for rp in info.raw_params} if info is not None else set()
    out = dict(types)
    for p, hints in params:
        owner = getattr(hints, "owner", None)
        if p.name in out or p.name in own_names or (owner is not None and unwrap_callable(owner) is own_fn):
            continue
        found = next((t for _, doc in doc_sources(hints, cls, method_name) if (t := _documented(doc).get(p.name))),
                     None)
        if found:
            out[p.name] = found
    return out
