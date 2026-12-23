"""
Parameter descriptions of NumPy, Google and Sphinx docstrings: read by the style scanners, written in any style.
"""
from __future__ import annotations

import ast
import re

from ._clean import clean_type
from ._google import google_titles, scan_google
from ._numpy import numpy_titles, scan_numpy
from ._scan import Unsure, lines_of
from ._sphinx import scan_sphinx, sphinx_fields
from .models import ParamDoc

__all__ = ["REFERENCE_NOTE", "ParamDoc", "add_param_docs", "detect_style", "param_docs", "type_matches",
           "with_added_entries"]

REFERENCE_NOTE = "Documents the forwarded parameters."

_NUMPY_AFTER_SEE_ALSO = ("notes", "references", "examples")

_GOOGLE_AFTER_SEE_ALSO = ("example", "examples", "note", "notes", "references", "todo")

_EPYDOC = re.compile(r"^@(?:param|type|return|rtype|raise|keyword)\b")


def detect_style(doc: str | None) -> str | None:
    """Return the style of *doc*: ``"numpy"``, ``"google"``, ``"sphinx"``, ``"plain"``, or ``None`` when unsure.

    ``"plain"`` is a docstring without any section; ``None`` means several styles, or one stubpy does not
    edit (Epydoc).

    Examples
    --------
    >>> detect_style("Args:\\n    x: The x.")
    'google'
    >>> detect_style("Summary.") , detect_style("Args:\\n    x: X.\\n:param y: Y.")
    ('plain', None)
    """
    lines = lines_of(doc)
    found = {style for style, hit in (
        ("numpy", numpy_titles(lines)), ("google", google_titles(lines)), ("sphinx", sphinx_fields(lines)),
        ("epydoc", [line for line in lines if _EPYDOC.match(line)]),
    ) if hit}
    if not found:
        return "plain"
    return found.pop() if len(found) == 1 and "epydoc" not in found else None


_PARSERS = {"numpy": scan_numpy, "google": scan_google, "sphinx": scan_sphinx}


def param_docs(doc: str | None) -> dict[str, ParamDoc] | None:
    """Return the parameters *doc* documents, by name; ``None`` when its style or layout is unclear.

    Examples
    --------
    >>> param_docs("Parameters\\n----------\\nx : int\\n    The x.")
    {'x': ParamDoc(name='x', type='int', description=('The x.',))}
    >>> param_docs(":param x: The x.\\n:type x: int")["x"].type
    'int'
    """
    style = detect_style(doc)
    if style is None:
        return None
    if style == "plain":
        return {}
    try:
        return _PARSERS[style](lines_of(doc)).entries
    except Unsure:
        return None


def _render(entry: ParamDoc, style: str, indent: str) -> list[str]:
    text = list(entry.description)
    if style == "numpy":
        return [f"{entry.name} : {entry.type}" if entry.type else entry.name,
                *(f"    {line}" if line else "" for line in text)]
    if style == "google":
        head = f"{indent}{entry.name} ({entry.type}):" if entry.type else f"{indent}{entry.name}:"
        return [f"{head} {text[0]}".rstrip() if text else head,
                *(f"{indent}    {line}" if line else "" for line in text[1:])]
    out = [f":param {entry.name}: {text[0]}".rstrip() if text else f":param {entry.name}:",
           *(f"    {line}" if line else "" for line in text[1:])]
    return out + ([f":type {entry.name}: {entry.type}"] if entry.type else [])


def _first_title(lines: list[str], style: str, names: tuple[str, ...] | None = None) -> int | None:
    """The line of the first section (of *names*, when given) of *style*."""
    if style == "numpy":
        found = [i for i in numpy_titles(lines) if names is None or lines[i].strip().lower() in names]
    elif style == "google":
        found = [i for i in google_titles(lines) if names is None or lines[i].strip()[:-1].strip().lower() in names]
    else:
        found = sphinx_fields(lines)
    return found[0] if found else None


def _splice(lines: list[str], at: int | None, block: list[str]) -> list[str]:
    """Insert *block* as its own paragraph at *at* (the end when ``None``)."""
    at = len(lines) if at is None else at
    head, tail = lines[:at], lines[at:]
    while head and not head[-1].strip():
        head.pop()
    while tail and not tail[0].strip():
        tail.pop(0)
    return [*head, *([""] if head else []), *block, *([""] if tail else []), *tail]


def _section_start(lines: list[str], style: str) -> int | None:
    """The first section line, or the first doctest paragraph of a docstring without sections."""
    found = _first_title(lines, style)
    if found is None:
        found = next((i for i, line in enumerate(lines)
                      if line.startswith(">>>") and (i == 0 or not lines[i - 1].strip())), None)
    return found


def _new_section(lines: list[str], style: str, rendered: list[str]) -> list[str]:
    head = {"numpy": ["Parameters", "----------"], "google": ["Args:"]}.get(style, [])
    return _splice(lines, _section_start(lines, style), [*head, *rendered])


def _reference(lines: list[str], style: str, refs: list[str]) -> list[str]:
    if style == "sphinx":
        return _splice(lines, None, [f".. seealso:: {ref}: {REFERENCE_NOTE}" for ref in refs])
    sep = " : " if style == "numpy" else ": "
    title = "See Also"
    existing = _first_title(lines, style, ("see also",))
    indent = "" if style == "numpy" else "    "
    block = [f"{indent}{ref}{sep}{REFERENCE_NOTE}" for ref in refs]
    if existing is not None:
        end = existing + (2 if style == "numpy" else 1)
        while end < len(lines) and lines[end].strip() and (style == "numpy" and end not in numpy_titles(lines)
                                                          or lines[end][0].isspace()):
            end += 1
        return [*lines[:end], *block, *lines[end:]]
    after = _first_title(lines, style, _NUMPY_AFTER_SEE_ALSO if style == "numpy" else _GOOGLE_AFTER_SEE_ALSO)
    if after is None and _first_title(lines, style) is None:
        after = _section_start(lines, style)
    head = [title, "-" * len(title)] if style == "numpy" else [f"{title}:"]
    return _splice(lines, after, [*head, *block])


def add_param_docs(doc: str | None, entries: list[ParamDoc], fallback: str = "numpy",
                   reference: list[str] | None = None) -> str | None:
    """Return *doc* with *entries* added to its parameter section in its own style; ``None`` for no change.

    Parameters the docstring already documents are skipped. A docstring without sections, or none at all, takes
    *fallback*'s style. With *reference*, those names are listed in a See Also entry (``.. seealso::`` for
    Sphinx) instead of the entries. A docstring whose style or layout is unclear is never edited.

    Parameters
    ----------
    doc : str or None
        The docstring to extend.
    entries : list of ParamDoc
        The entries to add, in order.
    fallback : str, optional
        The style of a new section in a docstring without one. Defaults to ``"numpy"``.
    reference : list of str, optional
        Names to point at instead of adding *entries*. Defaults to None.

    Returns
    -------
    str or None
        The new, cleaned docstring, or ``None`` when nothing changes or the docstring is unclear.

    Examples
    --------
    >>> print(add_param_docs("Draw.\\n\\nArgs:\\n    x: The x.", [ParamDoc("color", "str", ("Fill.",))]))
    Draw.
    <BLANKLINE>
    Args:
        x: The x.
        color (str): Fill.
    """
    style = detect_style(doc)
    if style is None:
        return None
    lines = lines_of(doc)
    if style == "plain":
        style = fallback if fallback in _PARSERS else "numpy"
    try:
        section = _PARSERS[style](lines)
    except Unsure:
        return None
    if reference:
        return "\n".join(_reference(lines, style, reference))
    todo = [e for e in entries if e.name not in section.entries]
    if not todo:
        return None
    if style == "sphinx" and section.insert_at is not None:
        rendered = [line for e in todo for line in _render(e, style, "")]
        return "\n".join([*lines[:section.insert_at], *rendered, *lines[section.insert_at:]])
    rendered = [line for e in todo for line in _render(e, style, section.indent or "    ")]
    if section.insert_at is None:
        return "\n".join(_new_section(lines, style, rendered))
    return "\n".join([*lines[:section.insert_at], *rendered, *lines[section.insert_at:]])


_REFERENCE_LINE = re.compile(rf"^\s*(?:\.\. seealso:: )?(?P<ref>[\w.]+)\s*:\s*{re.escape(REFERENCE_NOTE)}\s*$")


def with_added_entries(source: str, stub: str) -> str:
    """Return *source* plus the forwarded entries (or See Also reference) *stub* added to it.

    Used where a stub docstring is compared with or replaced by its runtime docstring, so the entries stubpy
    added are neither drift nor lost.

    Examples
    --------
    >>> stub = add_param_docs("Draw.", [ParamDoc("color", "", ("Fill.",))])
    >>> with_added_entries("Draw.", stub) == stub
    True
    """
    refs = [m["ref"] for line in lines_of(stub) if (m := _REFERENCE_LINE.match(line))]
    if refs:
        if any(_REFERENCE_LINE.match(line) for line in lines_of(source)):
            return source
        return add_param_docs(source, [], _style_of(stub), reference=refs) or source
    added, own = param_docs(stub), param_docs(source)
    if not added or own is None:
        return source
    extra = [e for name, e in added.items() if name not in own]
    return (add_param_docs(source, extra, _style_of(stub)) or source) if extra else source


def _style_of(doc: str) -> str:
    style = detect_style(doc)
    return style if style in _PARSERS else "numpy"


def type_matches(documented: str, annotation: str | None) -> bool:
    """Return ``True`` when a documented type says what *annotation* says, or there is no annotation.

    Examples
    --------
    >>> type_matches("int or None", "int | None"), type_matches("int", "float"), type_matches("int", None)
    (True, False, True)
    """
    if annotation is None:
        return True
    cleaned = clean_type(documented)
    if not cleaned:
        return False
    try:
        return ast.unparse(ast.parse(cleaned, mode="eval")) == ast.unparse(ast.parse(annotation, mode="eval"))
    except SyntaxError:
        return False
