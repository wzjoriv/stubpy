"""
Parameter descriptions of NumPy, Google and Sphinx docstrings: read into a neutral form, written in any of them.
"""
from __future__ import annotations

import ast
import inspect
import re
import textwrap
from dataclasses import dataclass

from ._clean import clean_type

__all__ = ["REFERENCE_NOTE", "ParamDoc", "add_param_docs", "detect_style", "param_docs", "type_matches",
           "with_added_entries"]

REFERENCE_NOTE = "Documents the forwarded parameters."

_DASHES = re.compile(r"^-{3,}\s*$")
_NUMPY_ENTRY = re.compile(r"^(?P<names>\*{0,2}\w+(?:\s*,\s*\*{0,2}\w+)*)\s*(?::\s*(?P<type>.*?))?\s*$")
_NUMPY_PARAMS = ("parameters", "params", "other parameters")
_NUMPY_AFTER_SEE_ALSO = ("notes", "references", "examples")

_GOOGLE_TITLE = re.compile(r"^(?P<title>[A-Za-z][A-Za-z ]*):\s*$")
_GOOGLE_SECTIONS = frozenset({
    "args", "arguments", "parameters", "params", "keyword args", "keyword arguments", "other parameters",
    "returns", "return", "yields", "yield", "raises", "attributes", "example", "examples", "note", "notes",
    "see also", "warning", "warnings", "todo", "references",
})
_GOOGLE_PARAMS = ("args", "arguments", "parameters", "params", "keyword args", "keyword arguments",
                  "other parameters")
_GOOGLE_ENTRY = re.compile(
    r"^(?P<name>\*{0,2}\w+)\s*(?:\((?P<type>[^()]*(?:\([^()]*\)[^()]*)*)\))?\s*(?:,\s*optional)?\s*:\s?(?P<text>.*)$")
_GOOGLE_AFTER_SEE_ALSO = ("example", "examples", "note", "notes", "references", "todo")

_SPHINX_FIELD = re.compile(r"^:(?P<kind>[A-Za-z]+)(?:\s+(?P<arg>[^:]*?))?\s*:(?P<text>.*)$")
_SPHINX_KINDS = frozenset({"param", "parameter", "arg", "argument", "key", "keyword", "type", "returns", "return",
                           "rtype", "raises", "raise", "except", "yields", "yield", "ytype", "var", "ivar", "cvar",
                           "vartype", "meta"})
_EPYDOC = re.compile(r"^@(?:param|type|return|rtype|raise|keyword)\b")


@dataclass(frozen=True)
class ParamDoc:
    """One documented parameter in a style-neutral form.

    Attributes
    ----------
    name : str
        The parameter name, without ``*`` / ``**``.
    type : str
        The documented type text, or ``""``.
    description : tuple of str
        The description lines, dedented.
    """
    name: str
    type: str = ""
    description: tuple[str, ...] = ()


class _Unsure(Exception):
    """The docstring is not clean enough to edit safely."""


@dataclass
class _Section:
    """Where one docstring documents parameters: the entries, and the line new entries go before."""
    entries: dict[str, ParamDoc]
    insert_at: int | None
    indent: str = ""


def _lines(doc: str | None) -> list[str]:
    return inspect.cleandoc(doc).expandtabs(4).splitlines() if doc and doc.strip() else []


def _numpy_titles(lines: list[str]) -> list[int]:
    return [i for i in range(len(lines) - 1)
            if lines[i].strip() and not lines[i][0].isspace() and _DASHES.match(lines[i + 1])]


def _google_titles(lines: list[str]) -> list[int]:
    return [i for i, line in enumerate(lines)
            if (m := _GOOGLE_TITLE.match(line)) and m["title"].strip().lower() in _GOOGLE_SECTIONS]


def _sphinx_fields(lines: list[str]) -> list[int]:
    return [i for i, line in enumerate(lines)
            if (m := _SPHINX_FIELD.match(line)) and m["kind"].lower() in _SPHINX_KINDS]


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
    lines = _lines(doc)
    found = {style for style, hit in (
        ("numpy", _numpy_titles(lines)), ("google", _google_titles(lines)), ("sphinx", _sphinx_fields(lines)),
        ("epydoc", [line for line in lines if _EPYDOC.match(line)]),
    ) if hit}
    if not found:
        return "plain"
    return found.pop() if len(found) == 1 and "epydoc" not in found else None


def _trim(block: list[str]) -> tuple[str, ...]:
    text = textwrap.dedent("\n".join(block)).strip("\n")
    return tuple(text.splitlines()) if text else ()


def _numpy_section(lines: list[str]) -> _Section:
    titles = _numpy_titles(lines)
    entries: dict[str, ParamDoc] = {}
    insert_at = None
    for n, start in enumerate(titles):
        if lines[start].strip().lower() not in _NUMPY_PARAMS:
            continue
        end = titles[n + 1] if n + 1 < len(titles) else len(lines)
        end = next((i for i in range(start + 3, end) if lines[i].startswith(">>>") and not lines[i - 1].strip()), end)
        head: tuple[list[str], str] | None = None
        body: list[str] = []
        last, starred = start + 1, None
        for i in range(start + 2, end):
            line = lines[i]
            if not line.strip():
                body.append("")
                continue
            if line[0].isspace():
                if head is None:
                    raise _Unsure
                body.append(line)
                last = i
                continue
            m = _NUMPY_ENTRY.match(line)
            if m is None:
                raise _Unsure
            _add(entries, head, body)
            head, body, last = ([n.strip().lstrip("*") for n in m["names"].split(",")], m["type"] or ""), [], i
            if m["names"].startswith("*") and starred is None:
                starred = i
        _add(entries, head, body)
        if insert_at is None:
            insert_at = starred if starred is not None else last + 1
    return _Section(entries, insert_at)


def _add(entries: dict[str, ParamDoc], head: tuple[list[str], str] | None, body: list[str],
         first: str = "") -> None:
    if head is None:
        return
    description = (first, *_trim(body)) if first else _trim(body)
    for name in head[0]:
        entries.setdefault(name, ParamDoc(name, head[1].strip(), description))


def _google_section(lines: list[str]) -> _Section:
    titles = _google_titles(lines)
    entries: dict[str, ParamDoc] = {}
    insert_at, indent = None, ""
    for n, start in enumerate(titles):
        if lines[start].strip().rstrip(":").strip().lower() not in _GOOGLE_PARAMS:
            continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() and not lines[i][0].isspace()),
                   len(lines))
        if n + 1 < len(titles) and titles[n + 1] < end:
            end = titles[n + 1]
        if end == start + 1 and end < len(lines) and not _GOOGLE_TITLE.match(lines[end]):
            raise _Unsure
        width = None
        head: tuple[list[str], str] | None = None
        first, body = "", []
        last, starred = start, None
        for i in range(start + 1, end):
            line = lines[i]
            if not line.strip():
                body.append("")
                continue
            depth = len(line) - len(line.lstrip())
            width = depth if width is None else width
            if depth > width and head is not None:
                body.append(line)
                last = i
                continue
            m = _GOOGLE_ENTRY.match(line.strip())
            if depth != width or m is None:
                raise _Unsure
            _add(entries, head, body, first)
            head, first, body, last = ([m["name"].lstrip("*")], m["type"] or ""), m["text"].strip(), [], i
            if m["name"].startswith("*") and starred is None:
                starred = i
        _add(entries, head, body, first)
        if insert_at is None:
            insert_at, indent = (starred if starred is not None else last + 1), " " * (width or 4)
    return _Section(entries, insert_at, indent)


def _sphinx_section(lines: list[str]) -> _Section:
    entries: dict[str, ParamDoc] = {}
    types: dict[str, str] = {}
    insert_at = starred = None
    i = 0
    while i < len(lines):
        m = _SPHINX_FIELD.match(lines[i])
        if m is None or m["kind"].lower() not in _SPHINX_KINDS:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() and lines[j][0].isspace():
            j += 1
        kind, arg = m["kind"].lower(), (m["arg"] or "").split()
        if kind in ("param", "parameter", "arg", "argument", "key", "keyword"):
            if not arg or len(arg) > 2 and kind != "param":
                raise _Unsure
            name = arg[-1].lstrip("*")
            entries.setdefault(name, ParamDoc(name, " ".join(arg[:-1]), (m["text"].strip(), *_trim(lines[i + 1:j]))))
            if arg[-1].startswith("*"):
                starred = i if starred is None else starred
            else:
                insert_at = j
        elif kind == "type" and len(arg) == 1:
            types[arg[0].lstrip("*")] = " ".join([m["text"].strip(), *(s.strip() for s in lines[i + 1:j])])
            if not arg[0].startswith("*"):
                insert_at = j
        i = j
    for name, text in types.items():
        if name in entries:
            entries[name] = ParamDoc(name, text, entries[name].description)
    if starred is not None and (insert_at is None or starred < insert_at):
        insert_at = starred
    return _Section(entries, insert_at)


_PARSERS = {"numpy": _numpy_section, "google": _google_section, "sphinx": _sphinx_section}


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
        return _PARSERS[style](_lines(doc)).entries
    except _Unsure:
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
        found = [i for i in _numpy_titles(lines) if names is None or lines[i].strip().lower() in names]
    elif style == "google":
        found = [i for i in _google_titles(lines) if names is None or lines[i].strip()[:-1].strip().lower() in names]
    else:
        found = _sphinx_fields(lines)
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
        while end < len(lines) and lines[end].strip() and (style == "numpy" and end not in _numpy_titles(lines)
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
    lines = _lines(doc)
    if style == "plain":
        style = fallback if fallback in _PARSERS else "numpy"
    try:
        section = _PARSERS[style](lines)
    except _Unsure:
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
    refs = [m["ref"] for line in _lines(stub) if (m := _REFERENCE_LINE.match(line))]
    if refs:
        if any(_REFERENCE_LINE.match(line) for line in _lines(source)):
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
