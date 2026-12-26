"""
The docstrings of a run, each parsed once, and the lookup of the one that documents a forwarded parameter.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Any

from stubpy.analysis.docstrings import DocstringTypes, parse_docstring_types
from stubpy.analysis.docstrings.params import ParamDoc, detect_style, param_docs
from stubpy.resolve import unwrap_callable
from stubpy.state.context import StubContext

from ..annotations.params import is_plain_annotation


def _doc(obj: Any) -> str | None:
    doc = getattr(obj, "__doc__", None) if obj is not None else None
    return doc if isinstance(doc, str) and doc.strip() else None


def owner_class(fn: Any) -> Any:
    """Return the class an ``__init__`` belongs to, looked up by qualified name in its module."""
    if getattr(fn, "__name__", "") != "__init__":
        return None
    obj: Any = getattr(fn, "__globals__", {})
    for part in getattr(fn, "__qualname__", "").split(".")[:-1]:
        obj = obj.get(part) if isinstance(obj, dict) else getattr(obj, part, None)
    return obj if isinstance(obj, type) else None


def _labelled(name: str, fn: Any) -> list[tuple[str, str]]:
    """*fn*'s docstring and, for ``__init__``, its class's."""
    found = [(name, _doc(fn))]
    owner = owner_class(fn)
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


def _doc_sources(hints: Any, cls: type | None, method_name: str | None) -> list[tuple[str, str]]:
    """``(label, docstring)`` pairs that may document a parameter whose hints are *hints*, nearest first.

    From source, the docstrings static resolution collected along the MRO (``SourceHints.docs``); at run time, the
    owner's (and its class's, for ``__init__``), after those of the same method on *cls*'s ancestors between them.
    """
    docs = getattr(hints, "docs", None)
    if docs:
        return list(docs)
    owner = getattr(hints, "owner", None)
    return _runtime_sources(owner, cls, method_name) if owner is not None else []


class ParsedDoc:
    """One docstring's views, each computed on first use: its style, its entries and its types."""

    def __init__(self, text: str) -> None:
        self.text = text

    @functools.cached_property
    def style(self) -> str | None:
        return detect_style(self.text)

    @functools.cached_property
    def entries(self) -> dict[str, ParamDoc]:
        return param_docs(self.text) or {}

    @functools.cached_property
    def types(self) -> DocstringTypes:
        return parse_docstring_types(self.text)

    @functools.cached_property
    def plain_types(self) -> dict[str, str]:
        return {k: v for k, v in self.types.params.items() if is_plain_annotation(v)}


@dataclass(frozen=True)
class Found:
    """The nearest docstring documenting a parameter: its label, the parsed docstring, and the entry or type."""
    label: str
    doc: ParsedDoc
    entry: ParamDoc | None = None
    type: str = ""


class DocIndex:
    """The docstrings of one run, keyed by text so each distinct text is parsed once.

    Examples
    --------
    >>> index, doc = DocIndex(), "Args:\\n    x (int): X.\\nReturns:\\n    float: Y."
    >>> index.parsed(doc).types.params
    {'x': 'int'}
    >>> index.parsed(doc) is index.parsed(doc)
    True
    """

    def __init__(self) -> None:
        self._parsed: dict[str, ParsedDoc] = {}

    def parsed(self, doc: str) -> ParsedDoc:
        """Return the parsed form of *doc*, parsing it on its first request."""
        found = self._parsed.get(doc)
        if found is None:
            found = self._parsed[doc] = ParsedDoc(doc)
        return found

    def sources(self, hints: Any, cls: type | None = None,
                method_name: str | None = None) -> list[tuple[str, ParsedDoc]]:
        """``(label, docstring)`` pairs that may document a parameter whose hints are *hints*, nearest first.

        From source, the docstrings static resolution collected along the MRO (``SourceHints.docs``); at run
        time, the owner's (and its class's, for ``__init__``), after those of the same method on *cls*'s
        ancestors between them.
        """
        return [(label, self.parsed(doc)) for label, doc in _doc_sources(hints, cls, method_name)]

    def find(self, hints: Any, name: str, cls: type | None = None, method_name: str | None = None,
             types: bool = False) -> Found | None:
        """Return the nearest source documenting *name*: an entry, or with *types* a builtins-and-``typing`` type."""
        for label, doc in self.sources(hints, cls, method_name):
            if types:
                if found := doc.plain_types.get(name):
                    return Found(label, doc, type=found)
            elif (entry := doc.entries.get(name)) is not None:
                return Found(label, doc, entry=entry)
        return None


def doc_index(ctx: StubContext) -> DocIndex:
    """The run's :class:`DocIndex`, made on first use when the run did not provide one."""
    if ctx.doc_index is None:
        ctx.doc_index = DocIndex()
    return ctx.doc_index
