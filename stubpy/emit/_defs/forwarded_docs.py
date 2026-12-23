"""
Descriptions of expanded ``*args`` / ``**kwargs`` parameters, carried into the stub function's docstring.
"""
from __future__ import annotations

import ast
import functools
from typing import Any

from stubpy._constants import VAR_KW, VAR_POS
from stubpy.analysis.docstrings.params import ParamDoc, add_param_docs, detect_style, param_docs, type_matches
from stubpy.analysis.harvest.models import FunctionInfo
from stubpy.resolve import ParamWithHints, signature_of, unwrap_callable
from stubpy.state.context import StubContext

from .inferred import _owner_class
from .layout import comment_start


@functools.lru_cache(maxsize=512)
def _entries(doc: str) -> dict[str, ParamDoc]:
    return param_docs(doc) or {}


def _doc(obj: Any) -> str | None:
    doc = getattr(obj, "__doc__", None) if obj is not None else None
    return doc if isinstance(doc, str) and doc.strip() else None


def _labelled(name: str, fn: Any) -> list[tuple[str, str]]:
    """*fn*'s docstring and, for ``__init__``, its class's."""
    found = [(name, _doc(fn))]
    owner = _owner_class(fn)
    if owner is not None:
        found.append((owner.__qualname__, _doc(owner)))
    return [(n, d) for n, d in found if d]


def _runtime_sources(owner: Any, cls: type | None, method_name: str | None) -> list[tuple[str, str]]:
    """Docstrings that may document a parameter defined by *owner*, nearest first.

    When *owner* is the same method further up *cls*'s MRO, every ancestor method between them comes first.
    """
    owner = unwrap_callable(owner)
    if cls is not None and method_name is not None:
        chain: list[tuple[str, str]] = []
        for base in cls.__mro__[1:]:
            fn = unwrap_callable(getattr(base.__dict__.get(method_name), "__func__", base.__dict__.get(method_name)))
            if fn is None:
                continue
            chain += _labelled(f"{base.__qualname__}.{method_name}", fn)
            if fn is owner:
                return chain
    return _labelled(getattr(owner, "__qualname__", "") or getattr(owner, "__name__", ""), owner)


def _sources(hints: Any, cls: type | None, method_name: str | None) -> list[tuple[str, str]]:
    docs = getattr(hints, "docs", None)
    if docs:
        return list(docs)
    owner = getattr(hints, "owner", None)
    return _runtime_sources(owner, cls, method_name) if owner is not None else []


def _annotations(param_strs: list[str]) -> dict[str, str | None]:
    """Each rendered parameter's annotation text by name (``None`` when unannotated)."""
    out: dict[str, str | None] = {}
    for text in param_strs:
        cut = comment_start(text)
        text = (text[:cut] if cut is not None else text).strip().rstrip(",")
        if text in ("*", "/"):
            continue
        try:
            fn = ast.parse(f"def _({text}): pass").body[0]
        except SyntaxError:
            continue
        assert isinstance(fn, ast.FunctionDef)
        args = fn.args
        for a in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
            if a is not None:
                out[a.arg] = ast.unparse(a.annotation) if a.annotation is not None else None
    return out


def own_param_names(fn: Any, info: FunctionInfo | None) -> set[str]:
    """The parameters a function declares itself, from its source or else its signature."""
    if info is not None:
        return {rp.name for rp in info.raw_params}
    sig = signature_of(fn) if fn is not None else None
    return set(sig.parameters) if sig is not None else set()


def forwarded_docstring(
    own_doc: str | None,
    params: list[ParamWithHints],
    own_names: set[str],
    param_strs: list[str],
    ctx: StubContext,
    cls: type | None = None,
    method_name: str | None = None,
) -> str | None:
    """Return *own_doc* with the descriptions of the forwarded parameters added; ``None`` for no change.

    A parameter not in *own_names* takes its entry from the nearest docstring that documents it. The documented
    type is kept only when it matches the stub's annotation. Above ``forward_docs_limit`` entries, a See Also
    reference to the sources is added instead.

    Parameters
    ----------
    own_doc : str or None
        The function's own docstring.
    params : list of tuple of (inspect.Parameter, dict)
        The stub's parameters with the hints of the function each came from.
    own_names : set of str
        The parameters the function itself declares.
    param_strs : list of str
        The rendered parameters, for the annotations.
    ctx : StubContext
        The current run context.
    cls : type, optional
        The class of a method, for the MRO between it and the source. Defaults to None.
    method_name : str, optional
        The method's name. Defaults to None.

    Returns
    -------
    str or None
        The new docstring, or ``None``.
    """
    if not ctx.config.forward_docs:
        return None
    documented = param_docs(own_doc)
    if documented is None:
        return None
    annotations: dict[str, str | None] | None = None  # parsed only once a typed entry needs checking
    entries: list[ParamDoc] = []
    labels: list[str] = []
    styles: list[str | None] = []
    for p, hints in params:
        if p.name in own_names or p.name in documented or p.kind in (VAR_POS, VAR_KW):
            continue
        for label, doc in _sources(hints, cls, method_name):
            entry = _entries(doc).get(p.name)
            if entry is None:
                continue
            if entry.type and annotations is None:
                annotations = _annotations(param_strs)
            if entry.type and not type_matches(entry.type, (annotations or {}).get(p.name)):
                entry = ParamDoc(entry.name, "", entry.description)
            entries.append(entry)
            if label not in labels:
                labels.append(label)
            styles.append(detect_style(doc))
            break
    if not entries:
        return None
    fallback = next((s for s in styles if s not in (None, "plain")), "numpy")
    if len(entries) > ctx.config.forward_docs_limit:
        return add_param_docs(own_doc, [], fallback, reference=labels)
    return add_param_docs(own_doc, entries, fallback)
