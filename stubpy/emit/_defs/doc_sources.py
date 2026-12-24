"""
The docstrings that may document a forwarded parameter, nearest first: one lookup for its type and its description.
"""
from __future__ import annotations

from typing import Any

from stubpy.resolve import unwrap_callable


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


def doc_sources(hints: Any, cls: type | None = None, method_name: str | None = None) -> list[tuple[str, str]]:
    """``(label, docstring)`` pairs that may document a parameter whose hints are *hints*, nearest first.

    From source, the docstrings static resolution collected along the MRO (``SourceHints.docs``); at run time, the
    owner's (and its class's, for ``__init__``), after those of the same method on *cls*'s ancestors between them.
    """
    docs = getattr(hints, "docs", None)
    if docs:
        return list(docs)
    owner = getattr(hints, "owner", None)
    return _runtime_sources(owner, cls, method_name) if owner is not None else []
